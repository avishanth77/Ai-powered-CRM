import logging
import re
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from accounts.models import User
from activity.models import ActivityLog
from activity.services import log_activity
from contacts.models import Contact
from notifications.models import Notification
from notifications.services.notification_service import NotificationService
from products.models import Product, LeadProduct
from .models import (
    Lead,
    LeadSource,
    LeadStage,
    Pipeline,
    WebsiteChatSession,
)
from .serializers import WebsiteChatSessionSerializer
from .services import execute_stage_task_automations
from .services.assignment import assign_lead_to_salesman

logger = logging.getLogger(__name__)


class ChatbotWebhookThrottle(AnonRateThrottle):
    scope = 'chatbot_webhook'


def _normalize_phone_digits(phone: str) -> str:
    return re.sub(r'\D', '', phone or '')


def _phones_match(phone_a: str, phone_b: str) -> bool:
    da = _normalize_phone_digits(phone_a)
    db = _normalize_phone_digits(phone_b)
    if len(da) < 7 or len(db) < 7:
        return False
    if da == db:
        return True
    if len(da) >= 10 and len(db) >= 10:
        return da[-10:] == db[-10:]
    return False


def _parse_iso_datetime(value):
    if not value:
        return None
    if hasattr(value, 'tzinfo'):
        return value
    dt = parse_datetime(str(value).strip())
    if dt and timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _normalize_messages(raw_messages):
    if raw_messages is None:
        return []
    if not isinstance(raw_messages, list):
        raise ValueError("'messages' must be a list of message objects.")
    normalized = []
    for item in raw_messages:
        if not isinstance(item, dict):
            continue
        raw_role = str(item.get('role') or item.get('sender') or 'visitor').strip().lower()
        role = 'bot' if raw_role in ('bot', 'assistant', 'ai', 'agent', 'system') else 'visitor'
        text = str(item.get('text') or item.get('content') or item.get('message') or '').strip()
        if not text:
            continue
        ts = item.get('timestamp') or item.get('created_at') or ''
        normalized.append({
            'role': role,
            'text': text,
            'timestamp': str(ts).strip() if ts else '',
        })
    return normalized


def _merge_messages(existing_messages, incoming_messages):
    existing = existing_messages if isinstance(existing_messages, list) else []
    if not incoming_messages:
        return existing
    if not existing:
        return incoming_messages

    # Full transcript re-send or expanded transcript from chatbot platform
    if len(incoming_messages) >= len(existing):
        return incoming_messages

    # Incremental update: append messages not already seen
    seen = {
        (m.get('role', ''), m.get('text', ''), m.get('timestamp', ''))
        for m in existing
        if isinstance(m, dict)
    }
    merged = list(existing)
    for msg in incoming_messages:
        key = (msg.get('role', ''), msg.get('text', ''), msg.get('timestamp', ''))
        if key not in seen:
            merged.append(msg)
            seen.add(key)
    return merged


def _find_matching_lead(phone: str, email: str, closed_behavior: str):
    """
    Match an existing Lead by normalized phone or case-insensitive email.
    Active leads take precedence over closed (won/lost) leads.
    """
    closed_slugs = ['won', 'lost']

    def _search(qs):
        digits = _normalize_phone_digits(phone)
        if len(digits) >= 7:
            suffix = digits[-7:]
            for candidate in qs.filter(phone__icontains=suffix).select_related('assigned_to', 'stage', 'pipeline'):
                if _phones_match(candidate.phone, phone):
                    return candidate
        if email:
            match = qs.filter(email__iexact=email).select_related('assigned_to', 'stage', 'pipeline').first()
            if match:
                return match
        return None

    active_qs = Lead.objects.exclude(stage__slug__in=closed_slugs).order_by('-updated_at', '-id')
    matched = _search(active_qs)
    if matched:
        return matched

    if closed_behavior == Product.ChatbotClosedLeadBehavior.ATTACH_EXISTING:
        closed_qs = Lead.objects.filter(stage__slug__in=closed_slugs).order_by('-updated_at', '-id')
        return _search(closed_qs)

    return None


def _find_unconverted_contact(phone: str, email: str):
    qs = Contact.objects.filter(lead__isnull=True).order_by('-updated_at', '-id')
    digits = _normalize_phone_digits(phone)
    if len(digits) >= 7:
        suffix = digits[-7:]
        for candidate in qs.filter(phone__icontains=suffix):
            if _phones_match(candidate.phone, phone):
                return candidate
    if email:
        return qs.filter(email__iexact=email).first()
    return None


def _resolve_initial_pipeline_and_stage(product):
    pipeline = Pipeline.get_for_product(product)
    stage = (
        LeadStage.objects.filter(pipeline=pipeline, slug='new', is_active=True).first()
        or LeadStage.objects.filter(pipeline=pipeline, name__iexact='new', is_active=True).first()
        or LeadStage.objects.filter(pipeline=pipeline, is_active=True)
        .exclude(slug__in=['won', 'lost'])
        .order_by('display_order', 'id')
        .first()
    )
    if not stage:
        stage, _ = LeadStage.objects.get_or_create(
            pipeline=pipeline,
            slug='new',
            defaults={'name': 'New', 'display_order': 1, 'is_active': True},
        )
    return pipeline, stage


def _resolve_source(product, raw_source: str):
    source_name = (product.chatbot_source_name or raw_source or f"{product.name} Chatbot").strip()[:100]
    lead_source = LeadSource.objects.filter(name__iexact=source_name, is_active=True).first()
    if not lead_source:
        lead_source, _ = LeadSource.objects.get_or_create(
            name=source_name,
            defaults={'is_active': True, 'description': 'Website AI Chatbot integration'},
        )
    return lead_source, source_name


def _build_contact_lead_info(ai_summary, detected_intent, product_interest, page_url, source_name):
    parts = [f"Website Chatbot ({source_name})"]
    if detected_intent:
        parts.append(f"Intent: {detected_intent}")
    if product_interest:
        parts.append(f"Product Interest: {product_interest}")
    if page_url:
        parts.append(f"Page: {page_url}")
    if ai_summary:
        parts.append(f"Summary: {ai_summary}")
    return "\n".join(parts)


@method_decorator(csrf_exempt, name='dispatch')
class WebsiteChatbotWebhookView(APIView):
    """
    POST /api/leads/chatbot-webhook/

    Authenticated server-to-server webhook for external website AI chatbots
    (e.g. entaura.ai) to push chat summaries, visitor details, and transcripts.
    Requires per-product X-Webhook-Secret header.
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [ChatbotWebhookThrottle]
    parser_classes = [JSONParser]

    def post(self, request, *args, **kwargs):
        raw_secret = (request.headers.get('X-Webhook-Secret') or '').strip()
        if not raw_secret:
            return Response(
                {'success': False, 'message': 'Missing X-Webhook-Secret header.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        product = Product.find_by_chatbot_secret(raw_secret)
        if not product:
            logger.warning('[ChatbotWebhook] Rejected request with invalid X-Webhook-Secret.')
            return Response(
                {'success': False, 'message': 'Invalid webhook secret.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not product.is_active or not product.chatbot_enabled:
            return Response(
                {'success': False, 'message': 'Website chatbot integration is disabled for this product.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = request.data if isinstance(request.data, dict) else {}

        # Optional explicit product check: reject mismatched product_code/product_id
        payload_product_code = str(data.get('product_code') or '').strip()
        payload_product_id = data.get('product_id')
        if payload_product_code and payload_product_code.lower() != product.code.lower():
            return Response(
                {'success': False, 'message': 'Secret key does not match the specified product_code.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if payload_product_id is not None and str(payload_product_id).strip() != str(product.id):
            return Response(
                {'success': False, 'message': 'Secret key does not match the specified product_id.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        session_id = str(data.get('session_id') or data.get('conversation_id') or '').strip()
        if not session_id:
            return Response(
                {'success': False, 'message': 'session_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        visitor = data.get('visitor') if isinstance(data.get('visitor'), dict) else {}
        visitor_name = str(
            visitor.get('name') or data.get('visitor_name') or data.get('name') or ''
        ).strip()[:150]
        visitor_email = str(
            visitor.get('email') or data.get('visitor_email') or data.get('email') or ''
        ).strip()
        visitor_phone = str(
            visitor.get('phone') or data.get('visitor_phone') or data.get('phone') or ''
        ).strip()[:30]
        visitor_company = str(
            visitor.get('company') or visitor.get('company_name') or data.get('company_name') or ''
        ).strip()[:150]

        if visitor_email and '@' not in visitor_email:
            return Response(
                {'success': False, 'message': 'Invalid visitor email format.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            incoming_messages = _normalize_messages(data.get('messages'))
        except ValueError as exc:
            return Response(
                {'success': False, 'message': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ai_summary = str(data.get('ai_summary') or data.get('summary') or '').strip()
        detected_intent = str(data.get('detected_intent') or data.get('intent') or '').strip()[:255]
        product_interest = str(data.get('product_interest') or product.name or '').strip()[:255]
        page_url = str(data.get('page_url') or '').strip()[:500]
        raw_source = str(data.get('source') or '').strip()
        started_at = _parse_iso_datetime(data.get('started_at'))
        ended_at = _parse_iso_datetime(data.get('ended_at'))
        extra_metadata = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}

        lead_source, source_name = _resolve_source(product, raw_source)

        with transaction.atomic():
            existing = (
                WebsiteChatSession.objects.select_for_update()
                .filter(product=product, session_id=session_id)
                .first()
            )

            if existing:
                old_msg_count = len(existing.messages) if isinstance(existing.messages, list) else 0
                old_summary = existing.ai_summary
                existing.source = source_name
                if visitor_name:
                    existing.visitor_name = visitor_name
                if visitor_email:
                    existing.visitor_email = visitor_email
                if visitor_phone:
                    existing.visitor_phone = visitor_phone
                if visitor_company:
                    existing.visitor_company = visitor_company
                if ai_summary:
                    existing.ai_summary = ai_summary
                if detected_intent:
                    existing.detected_intent = detected_intent
                if product_interest:
                    existing.product_interest = product_interest
                if page_url:
                    existing.page_url = page_url
                if started_at:
                    existing.started_at = started_at
                if ended_at:
                    existing.ended_at = ended_at
                if extra_metadata:
                    existing.metadata = {**(existing.metadata or {}), **extra_metadata}

                existing.messages = _merge_messages(existing.messages, incoming_messages)

                # If session wasn't linked to a Lead yet, attempt matching now with newly arrived contact info
                if existing.lead_id is None:
                    matched_lead = _find_matching_lead(
                        existing.visitor_phone,
                        existing.visitor_email,
                        product.chatbot_closed_lead_behavior,
                    )
                    if matched_lead:
                        existing.lead = matched_lead
                        LeadProduct.objects.get_or_create(
                            lead=matched_lead,
                            product=product,
                            defaults={'unit_price': product.unit_price, 'quantity': 1},
                        )

                existing.save()

                new_msg_count = len(existing.messages) if isinstance(existing.messages, list) else 0
                if existing.lead_id and (new_msg_count > old_msg_count or (ai_summary and ai_summary != old_summary)):
                    log_activity(
                        entity_type=ActivityLog.EntityType.LEAD,
                        entity_id=existing.lead_id,
                        action=ActivityLog.ActionType.LEAD_UPDATED,
                        new_value={
                            'website_chat_session_id': existing.session_id,
                            'source': existing.source,
                            'message_count': new_msg_count,
                            'detected_intent': existing.detected_intent,
                        },
                        performed_by=None,
                        notes=f"Website chat ({existing.source}) updated ({new_msg_count} messages).",
                    )

                return Response({
                    'success': True,
                    'created': False,
                    'message': 'Website chat session updated.',
                    'data': WebsiteChatSessionSerializer(existing).data,
                }, status=status.HTTP_200_OK)

            # New session validation
            if not (visitor_email or visitor_phone or visitor_name or incoming_messages or ai_summary):
                return Response(
                    {'success': False, 'message': 'Provide visitor details, messages, or ai_summary.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            matched_lead = _find_matching_lead(
                visitor_phone,
                visitor_email,
                product.chatbot_closed_lead_behavior,
            )

            if matched_lead:
                LeadProduct.objects.get_or_create(
                    lead=matched_lead,
                    product=product,
                    defaults={'unit_price': product.unit_price, 'quantity': 1},
                )
                linked_contact = Contact.objects.filter(lead=matched_lead).first()

                chat_session = WebsiteChatSession.objects.create(
                    session_id=session_id,
                    source=source_name,
                    lead=matched_lead,
                    contact=linked_contact,
                    product=product,
                    visitor_name=visitor_name,
                    visitor_email=visitor_email or None,
                    visitor_phone=visitor_phone,
                    visitor_company=visitor_company,
                    messages=incoming_messages,
                    ai_summary=ai_summary,
                    detected_intent=detected_intent,
                    product_interest=product_interest,
                    page_url=page_url,
                    metadata=extra_metadata,
                    started_at=started_at,
                    ended_at=ended_at,
                )

                log_activity(
                    entity_type=ActivityLog.EntityType.LEAD,
                    entity_id=matched_lead.id,
                    action=ActivityLog.ActionType.NOTE_ADDED,
                    new_value={
                        'website_chat_session_id': chat_session.session_id,
                        'source': source_name,
                        'product': product.name,
                        'detected_intent': detected_intent,
                        'message_count': len(incoming_messages),
                    },
                    performed_by=None,
                    notes=f"Website chat ({source_name}) attached to lead: {detected_intent or ai_summary or session_id}",
                )

                if matched_lead.assigned_to:
                    NotificationService.create_notification(
                        recipient=matched_lead.assigned_to,
                        notification_type=Notification.NotificationType.SYSTEM,
                        title=f"New {source_name} Chat on Lead",
                        message=(
                            f"Visitor {visitor_name or visitor_email or visitor_phone or 'Prospect'} chatted on "
                            f"{source_name} ({detected_intent or product.name})."
                        ),
                        entity_type='lead',
                        entity_id=matched_lead.id,
                        action_url=f"/leads/{matched_lead.id}?tab=website-chat",
                        priority=Notification.Priority.HIGH,
                        allow_self=True,
                    )

                return Response({
                    'success': True,
                    'created': True,
                    'matched_existing_lead': True,
                    'message': 'Website chat attached to existing lead.',
                    'data': WebsiteChatSessionSerializer(chat_session).data,
                }, status=status.HTTP_201_CREATED)

            # No existing Lead matched — check product's unmatched visitor rule
            lead_info_text = _build_contact_lead_info(
                ai_summary, detected_intent, product_interest, page_url, source_name
            )

            if product.chatbot_unmatched_behavior == Product.ChatbotUnmatchedBehavior.CREATE_CONTACT:
                contact = _find_unconverted_contact(visitor_phone, visitor_email)
                if contact:
                    if visitor_name and not contact.name:
                        contact.name = visitor_name
                    if visitor_company and not contact.company_name:
                        contact.company_name = visitor_company
                    if lead_info_text:
                        contact.lead_info = (
                            f"{contact.lead_info}\n\n{lead_info_text}".strip()
                            if contact.lead_info else lead_info_text
                        )
                    contact.save()
                else:
                    contact = Contact.objects.create(
                        name=visitor_name or visitor_email or visitor_phone or 'Website Visitor',
                        phone=visitor_phone,
                        email=visitor_email or None,
                        company_name=visitor_company,
                        lead_info=lead_info_text,
                        source=lead_source,
                    )

                chat_session = WebsiteChatSession.objects.create(
                    session_id=session_id,
                    source=source_name,
                    lead=None,
                    contact=contact,
                    product=product,
                    visitor_name=visitor_name,
                    visitor_email=visitor_email or None,
                    visitor_phone=visitor_phone,
                    visitor_company=visitor_company,
                    messages=incoming_messages,
                    ai_summary=ai_summary,
                    detected_intent=detected_intent,
                    product_interest=product_interest,
                    page_url=page_url,
                    metadata=extra_metadata,
                    started_at=started_at,
                    ended_at=ended_at,
                )

                supervisors = User.objects.filter(
                    role__in=[User.Role.ADMIN, User.Role.MANAGER],
                    is_active=True,
                )
                for supervisor in supervisors:
                    NotificationService.create_notification(
                        recipient=supervisor,
                        notification_type=Notification.NotificationType.SYSTEM,
                        title="New Website Chatbot Contact",
                        message=f"Captured new contact {contact.name} via {source_name} ({product.name}).",
                        entity_type='contact',
                        entity_id=contact.id,
                        action_url="/contacts",
                        priority=Notification.Priority.NORMAL,
                        allow_self=True,
                    )

                return Response({
                    'success': True,
                    'created': True,
                    'matched_existing_lead': False,
                    'message': 'Website chat captured as a new Contact.',
                    'data': WebsiteChatSessionSerializer(chat_session).data,
                }, status=status.HTTP_201_CREATED)

            # Option A (Default): Auto-create Lead + linked Contact
            target_pipeline, initial_stage = _resolve_initial_pipeline_and_stage(product)
            lead_name = visitor_name or visitor_email or visitor_phone or 'Website Visitor'
            final_phone = visitor_phone if visitor_phone else 'Not provided'

            lead = Lead.objects.create(
                name=lead_name,
                phone=final_phone,
                email=visitor_email or None,
                company_name=visitor_company or None,
                source=lead_source,
                pipeline=target_pipeline,
                stage=initial_stage,
                priority=Lead.Priority.MEDIUM,
                customer_requirements=ai_summary or detected_intent or '',
                assigned_to=None,
                created_by=None,
            )

            LeadProduct.objects.create(
                lead=lead,
                product=product,
                unit_price=product.unit_price,
                quantity=1,
            )

            contact = _find_unconverted_contact(visitor_phone, visitor_email)
            if contact:
                contact.lead = lead
                contact.converted_at = timezone.now()
                if visitor_name and not contact.name:
                    contact.name = visitor_name
                if lead_info_text and not contact.lead_info:
                    contact.lead_info = lead_info_text
                contact.save(update_fields=['lead', 'converted_at', 'name', 'lead_info', 'updated_at'])
            else:
                contact = Contact.objects.create(
                    name=lead_name,
                    phone=visitor_phone,
                    email=visitor_email or None,
                    company_name=visitor_company,
                    lead_info=lead_info_text,
                    source=lead_source,
                    lead=lead,
                    converted_at=timezone.now(),
                )

            assigned_user = assign_lead_to_salesman(
                lead,
                channel='web_to_lead',
                product=product,
                commit=True,
            )
            if assigned_user and contact.assigned_to_id != assigned_user.id:
                contact.assigned_to = assigned_user
                contact.save(update_fields=['assigned_to', 'updated_at'])

            execute_stage_task_automations(
                lead=lead,
                new_stage=initial_stage,
                old_stage=None,
                actor=None,
            )

            chat_session = WebsiteChatSession.objects.create(
                session_id=session_id,
                source=source_name,
                lead=lead,
                contact=contact,
                product=product,
                visitor_name=visitor_name,
                visitor_email=visitor_email or None,
                visitor_phone=visitor_phone,
                visitor_company=visitor_company,
                messages=incoming_messages,
                ai_summary=ai_summary,
                detected_intent=detected_intent,
                product_interest=product_interest,
                page_url=page_url,
                metadata=extra_metadata,
                started_at=started_at,
                ended_at=ended_at,
            )

            log_activity(
                entity_type=ActivityLog.EntityType.LEAD,
                entity_id=lead.id,
                action=ActivityLog.ActionType.LEAD_CREATED,
                new_value={
                    'name': lead.name,
                    'phone': lead.phone,
                    'email': lead.email,
                    'source': source_name,
                    'product': product.name,
                    'pipeline': target_pipeline.name,
                    'stage': initial_stage.name,
                    'website_chat_session_id': chat_session.session_id,
                },
                performed_by=None,
                notes=f"Lead captured via {source_name} website chatbot ({product.name}).",
            )

            if assigned_user:
                NotificationService.notify_lead_assigned(
                    lead=lead,
                    assignee=assigned_user,
                    actor=None,
                )

            supervisors = User.objects.filter(
                role__in=[User.Role.ADMIN, User.Role.MANAGER],
                is_active=True,
            )
            if assigned_user:
                supervisors = supervisors.exclude(id=assigned_user.id)

            for supervisor in supervisors:
                NotificationService.create_notification(
                    recipient=supervisor,
                    notification_type=Notification.NotificationType.SYSTEM,
                    title="New Website Chatbot Lead",
                    message=f"New lead {lead.name} captured from {source_name} ({product.name}).",
                    entity_type='lead',
                    entity_id=lead.id,
                    action_url=f"/leads/{lead.id}?tab=website-chat",
                    priority=Notification.Priority.NORMAL,
                    allow_self=True,
                )

            return Response({
                'success': True,
                'created': True,
                'matched_existing_lead': False,
                'message': 'Website chat captured as a new Lead.',
                'data': WebsiteChatSessionSerializer(chat_session).data,
            }, status=status.HTTP_201_CREATED)

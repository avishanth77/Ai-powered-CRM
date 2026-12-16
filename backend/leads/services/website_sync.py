import logging
import re
from datetime import datetime
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from activity.models import ActivityLog
from contacts.models import Contact
from customers.models import Customer
from leads.models import (
    Lead,
    LeadNote,
    LeadSource,
    LeadStage,
    Pipeline,
    WebsiteInquiry,
    WebsiteProfile,
)
from leads.services import assign_lead_to_salesman, execute_stage_task_automations
from notifications.models import Notification
from notifications.services.notification_service import NotificationService
from products.models import LeadProduct, Product

logger = logging.getLogger(__name__)
User = get_user_model()

CAPTURE_METHOD_SOURCE_MAP = {
    'contact': 'entaura.ai: Contact form',
    'demo': 'entaura.ai: Book a demo',
    'calendar': 'entaura.ai: Calendar booking',
    'chat': 'entaura.ai: Chat',
    'try': 'entaura.ai: Live demo (Try)',
    'intent': 'entaura.ai: Website popup',
    'exit': 'entaura.ai: Website popup',
    'cta': 'entaura.ai: Website popup',
    'updates': 'entaura.ai: Updates signup',
}

COMPANY_SIZE_MAP = {
    '1–10 people': '1-10',
    '1-10 people': '1-10',
    '11–50 people': '11-50',
    '11-50 people': '11-50',
    '51–200 people': '51-200',
    '51-200 people': '51-200',
    'more than 1,000': '1000+',
    'more than 1000': '1000+',
    '1000+': '1000+',
}

ENQUIRY_ACTIVITY_MAP = {
    'contact_enquiry': ActivityLog.ActionType.WEBSITE_ENQUIRY,
    'demo_request': ActivityLog.ActionType.WEBSITE_DEMO_REQUESTED,
    'calendar_booking': ActivityLog.ActionType.WEBSITE_DEMO_BOOKED,
}

ACTIVITY_KIND_MAP = {
    'google_sign_in': ActivityLog.ActionType.WEBSITE_SIGN_IN,
    'chat_answer': ActivityLog.ActionType.WEBSITE_CHAT_ANSWERS,
    'lead_form': ActivityLog.ActionType.WEBSITE_LEAD_CAPTURED,
    'updates_signup': ActivityLog.ActionType.WEBSITE_LEAD_CAPTURED,
}

SKIPPED_CLASSIFICATIONS = {
    WebsiteProfile.Classification.INTERNAL,
    WebsiteProfile.Classification.TEST,
    WebsiteProfile.Classification.SPAM,
}


def _parse_dt(val):
    if not val:
        return None
    if isinstance(val, datetime):
        dt = val
    else:
        dt = parse_datetime(str(val))
    if dt and timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.utc)
    return dt


def _digits_only(phone: str) -> str:
    return re.sub(r'\D', '', phone or '')


def _email_domain(email: str) -> str:
    if not email or '@' not in email:
        return ''
    return email.rsplit('@', 1)[1].strip().lower()


def _is_closed_lead(lead: Lead) -> bool:
    if not lead or not lead.stage_id:
        return False
    slug = (lead.stage.slug or '').lower()
    return slug in ('won', 'lost')


def _get_source_for_payload(capture_method: str, mode: str) -> LeadSource:
    if mode == 'test':
        src, _ = LeadSource.objects.get_or_create(
            name='entaura.ai: TEST',
            defaults={'is_active': True},
        )
        return src
    name = CAPTURE_METHOD_SOURCE_MAP.get((capture_method or '').strip().lower(), 'entaura.ai: Chat')
    src, _ = LeadSource.objects.get_or_create(name=name, defaults={'is_active': True})
    return src


def _resolve_products(codes) -> list:
    if not codes:
        return []
    resolved = []
    seen = set()
    for raw_code in codes:
        code = str(raw_code or '').strip().lower()
        if not code or code in seen:
            continue
        seen.add(code)
        prod = Product.objects.filter(code__iexact=code, is_active=True).first()
        if prod:
            resolved.append(prod)
    return resolved


def _resolve_pipeline_and_stage(first_product):
    pipeline = None
    if first_product:
        pipeline = Pipeline.get_for_product(first_product)
    if not pipeline:
        pipeline = (
            Pipeline.objects.filter(is_default=True, is_active=True).first()
            or Pipeline.objects.filter(is_active=True).order_by('id').first()
        )
    stage = None
    if pipeline:
        stage = (
            LeadStage.objects.filter(pipeline=pipeline, slug='new', is_active=True).first()
            or LeadStage.objects.filter(pipeline=pipeline, is_active=True).order_by('display_order', 'id').first()
        )
    return pipeline, stage


def _apply_touch(profile: WebsiteProfile, prefix: str, touch: dict, force: bool = False):
    if not isinstance(touch, dict) or not touch:
        return
    touch_at = _parse_dt(touch.get('at'))
    if prefix == 'first':
        if profile.first_touch_at is not None and not force:
            return
    else:
        if profile.latest_touch_at is not None and touch_at is not None and touch_at <= profile.latest_touch_at:
            return
        if profile.latest_touch_at is not None and touch_at is None:
            return

    setattr(profile, f'{prefix}_channel', (touch.get('channel') or '')[:40])
    setattr(profile, f'{prefix}_utm_source', (touch.get('utm_source') or '')[:100])
    setattr(profile, f'{prefix}_utm_medium', (touch.get('utm_medium') or '')[:100])
    setattr(profile, f'{prefix}_utm_campaign', (touch.get('utm_campaign') or '')[:150])
    setattr(profile, f'{prefix}_utm_term', (touch.get('utm_term') or '')[:150])
    setattr(profile, f'{prefix}_utm_content', (touch.get('utm_content') or '')[:150])
    setattr(profile, f'{prefix}_click_id', bool(touch.get('click_id', False)))
    setattr(profile, f'{prefix}_referrer_host', (touch.get('referrer_host') or '')[:200])
    setattr(profile, f'{prefix}_landing_page', (touch.get('landing_page') or '')[:500])
    if touch_at is not None:
        setattr(profile, f'{prefix}_touch_at', touch_at)


def _format_chat_requirements(chat_answers: dict) -> str:
    if not isinstance(chat_answers, dict) or not chat_answers:
        return ''
    parts = []
    for key in ('goal', 'tools', 'data', 'industry', 'size', 'hosting', 'region', 'partner'):
        val = chat_answers.get(key)
        if val:
            parts.append(f"{key.capitalize()}: {val}")
    return ' / '.join(parts)


def _find_possible_duplicate_contact(email: str, phone: str, exclude_contact_id=None):
    digits = _digits_only(phone)
    if len(digits) >= 10:
        qs = Contact.objects.exclude(phone='')
        if exclude_contact_id:
            qs = qs.exclude(id=exclude_contact_id)
        for c in qs.only('id', 'phone'):
            if _digits_only(c.phone) == digits:
                return c

    domain = _email_domain(email)
    public_domains = set(getattr(settings, 'WEBSITE_SYNC_PUBLIC_EMAIL_DOMAINS', []))
    if domain and domain not in public_domains:
        qs = Contact.objects.filter(email__iendswith=f'@{domain}')
        if exclude_contact_id:
            qs = qs.exclude(id=exclude_contact_id)
        dup = qs.order_by('-created_at').first()
        if dup:
            return dup
    return None


def _handle_deletion(profile: WebsiteProfile, website_lead_id: str) -> dict:
    contact = profile.contact
    lead_ids = set(
        WebsiteInquiry.objects.filter(profile=profile, lead_id__isnull=False).values_list('lead_id', flat=True)
    )
    if profile.lead_id:
        lead_ids.add(profile.lead_id)

    WebsiteInquiry.objects.filter(profile=profile).delete()
    if lead_ids:
        LeadNote.objects.filter(
            lead_id__in=lead_ids,
        ).filter(
            Q(note_text__startswith='Website question:') | Q(note_text__startswith='Website enquiry:')
        ).update(note_text='[Website data removed]')
        Lead.objects.filter(id__in=lead_ids).update(website_deleted_flag=True)

    profile.delete()
    return {
        'website_lead_id': str(website_lead_id),
        'status': 'updated',
        'contact_id': contact.id if contact else None,
        'lead_id': next(iter(lead_ids), None),
        'created': [],
        'flags': ['deleted'],
    }


def _create_enquiries_and_activities(
    payload: dict,
    profile: WebsiteProfile,
    contact: Contact,
    lead: Lead,
    email_verified: bool,
    linked_existing: bool,
    created_items: list,
):
    new_inquiries = []
    for enq in payload.get('enquiries') or []:
        ext_id = str(enq.get('external_id') or '').strip()[:64]
        if not ext_id or WebsiteInquiry.objects.filter(external_id=ext_id).exists():
            continue
        kind = enq.get('kind') or WebsiteInquiry.Kind.CONTACT_ENQUIRY
        if kind not in dict(WebsiteInquiry.Kind.choices):
            kind = WebsiteInquiry.Kind.CONTACT_ENQUIRY
        occurred_at = _parse_dt(enq.get('occurred_at'))
        inq = WebsiteInquiry.objects.create(
            external_id=ext_id,
            kind=kind,
            profile=profile,
            contact=contact,
            lead=lead,
            name=(payload.get('name') or '') if (email_verified or not linked_existing) else '',
            email=payload.get('email') or '',
            phone=(payload.get('phone') or '') if (email_verified or not linked_existing) else '',
            company_name=(payload.get('company') or '') if (email_verified or not linked_existing) else '',
            subject=kind.replace('_', ' ').title(),
            message=enq.get('message') or '',
            interests=enq.get('interests') or [],
            products=enq.get('products') or [],
            page_url=(enq.get('page') or '')[:500],
            touch=enq.get('touch') or {},
            website_status=(enq.get('status') or '')[:20],
            meeting_at=_parse_dt(enq.get('meeting_at')),
            occurred_at=occurred_at,
        )
        new_inquiries.append(inq)
        if 'inquiry' not in created_items:
            created_items.append('inquiry')

        if lead:
            action = ENQUIRY_ACTIVITY_MAP.get(kind, ActivityLog.ActionType.WEBSITE_ENQUIRY)
            ActivityLog.objects.create(
                entity_type=ActivityLog.EntityType.LEAD,
                entity_id=str(lead.id),
                action=action,
                new_value={'external_id': ext_id, 'kind': kind, 'page': inq.page_url},
                notes=f"Website {kind.replace('_', ' ')}",
            )
            if inq.message:
                note_body = f"Website enquiry: {inq.message}"
                if not LeadNote.objects.filter(lead=lead, note_text=note_body).exists():
                    LeadNote.objects.create(
                        lead=lead,
                        note_type=LeadNote.NoteType.GENERAL,
                        note_text=note_body,
                    )

    for act in payload.get('activities') or []:
        ext_id = str(act.get('external_id') or '').strip()[:64]
        if not ext_id or WebsiteInquiry.objects.filter(external_id=ext_id).exists():
            continue
        act_kind = act.get('kind') or ''
        # Record activity tracking row only when lead exists (no Lead => profile holds history)
        if lead:
            action = ACTIVITY_KIND_MAP.get(act_kind, ActivityLog.ActionType.WEBSITE_LEAD_CAPTURED)
            # Avoid duplicate ActivityLog for the same external_id
            if not ActivityLog.objects.filter(
                entity_type=ActivityLog.EntityType.LEAD,
                entity_id=str(lead.id),
                new_value__external_id=ext_id,
            ).exists():
                ActivityLog.objects.create(
                    entity_type=ActivityLog.EntityType.LEAD,
                    entity_id=str(lead.id),
                    action=action,
                    new_value={'external_id': ext_id, 'kind': act_kind},
                    notes=f"Website activity: {act_kind}",
                )
                if 'activity' not in created_items:
                    created_items.append('activity')

    return new_inquiries


def _notify_website_activity(lead: Lead, created_lead: bool, new_inquiries: list):
    if not lead:
        return
    if not created_lead and not new_inquiries:
        return

    recipients = []
    if lead.assigned_to_id:
        recipients = [lead.assigned_to]
    else:
        recipients = list(User.objects.filter(role__in=['ADMIN', 'MANAGER'], is_active=True))

    if not recipients:
        return

    title = 'New website lead' if created_lead else 'New website enquiry'
    message = (
        f"Website lead '{lead.name}' was created from entaura.ai."
        if created_lead
        else f"New website activity received for lead '{lead.name}'."
    )
    for recipient in recipients:
        NotificationService.create_notification(
            recipient=recipient,
            notification_type=Notification.NotificationType.SYSTEM,
            title=title,
            message=message,
            entity_type='LEAD',
            entity_id=str(lead.id),
        )


def apply_person(payload: dict, mode: str = 'live', dry_run: bool = False) -> dict:
    """
    Apply a single website person payload idempotently inside a transaction.
    Never logs personal data.
    """
    website_lead_id = payload.get('website_lead_id')
    if not website_lead_id:
        return {
            'website_lead_id': None,
            'status': 'error',
            'code': 'missing_website_lead_id',
            'contact_id': None,
            'lead_id': None,
            'created': [],
            'flags': [],
        }

    with transaction.atomic():
        sid = transaction.savepoint() if dry_run else None
        result = _apply_person_inner(payload, mode=mode, dry_run=dry_run)
        if dry_run and sid is not None:
            transaction.savepoint_rollback(sid)
        return result


def _apply_person_inner(payload: dict, mode: str, dry_run: bool) -> dict:
    website_lead_id = str(payload['website_lead_id'])
    classification = (payload.get('classification') or WebsiteProfile.Classification.UNCLASSIFIED).strip().lower()
    if classification not in dict(WebsiteProfile.Classification.choices):
        classification = WebsiteProfile.Classification.UNCLASSIFIED

    email = (payload.get('email') or '').strip()
    phone = (payload.get('phone') or '').strip()
    name = (payload.get('name') or '').strip()
    company = (payload.get('company') or '').strip()
    email_verified = bool(payload.get('email_verified', False))
    updated_at = _parse_dt(payload.get('updated_at')) or timezone.now()

    created_items = []
    flags = []

    profile = (
        WebsiteProfile.objects.select_for_update(of=('self',))
        .select_related('contact', 'lead', 'lead__stage')
        .filter(website_lead_id=website_lead_id)
        .first()
    )

    # Deletion request
    if payload.get('deleted'):
        if not profile:
            return {
                'website_lead_id': website_lead_id,
                'status': 'skipped',
                'reason': 'not_found_for_delete',
                'contact_id': None,
                'lead_id': None,
                'created': [],
                'flags': [],
            }
        return _handle_deletion(profile, website_lead_id)

    # Step 1: Skip check for new internal/test/spam
    if not profile and classification in SKIPPED_CLASSIFICATIONS:
        return {
            'website_lead_id': website_lead_id,
            'status': 'skipped',
            'reason': classification,
            'contact_id': None,
            'lead_id': None,
            'created': [],
            'flags': [],
        }

    # Step 8 on existing profile if classification changed to skipped type
    if profile and classification in SKIPPED_CLASSIFICATIONS:
        old_class = profile.classification
        if old_class != classification:
            profile.classification = classification
            profile.classification_reason = (payload.get('classification_reason') or '')[:200]
            profile.website_updated_at = max(profile.website_updated_at, updated_at)
            profile.save(update_fields=['classification', 'classification_reason', 'website_updated_at', 'synced_at'])
            if profile.lead_id:
                ActivityLog.objects.create(
                    entity_type=ActivityLog.EntityType.LEAD,
                    entity_id=str(profile.lead_id),
                    action=ActivityLog.ActionType.WEBSITE_TYPE_CHANGED,
                    old_value={'classification': old_class},
                    new_value={'classification': classification},
                    notes=f"Website lead classification changed from {old_class} to {classification}",
                )
            return {
                'website_lead_id': website_lead_id,
                'status': 'updated',
                'contact_id': profile.contact_id,
                'lead_id': profile.lead_id,
                'created': [],
                'flags': ['type_changed'],
            }
        return {
            'website_lead_id': website_lead_id,
            'status': 'unchanged',
            'contact_id': profile.contact_id,
            'lead_id': profile.lead_id,
            'created': [],
            'flags': [],
        }

    # Step 2: Stale check for existing profile
    if profile and updated_at <= profile.website_updated_at:
        new_inqs = _create_enquiries_and_activities(
            payload, profile, profile.contact, profile.lead,
            email_verified=profile.email_verified, linked_existing=True, created_items=created_items,
        )
        return {
            'website_lead_id': website_lead_id,
            'status': 'updated' if created_items else 'unchanged',
            'contact_id': profile.contact_id,
            'lead_id': profile.lead_id,
            'created': created_items,
            'flags': flags,
        }

    # Step 3 & 4: Find or create Contact + WebsiteProfile when no profile exists
    linked_existing = False
    matched_open_lead = None
    matched_closed_customer = False
    dup_contact = None
    created_contact = False

    if not profile:
        if email:
            open_leads = list(
                Lead.objects.select_related('stage', 'source_contact')
                .filter(email__iexact=email)
                .exclude(stage__slug__in=['won', 'lost'])
                .order_by('-updated_at', '-id')
            )
            if open_leads:
                matched_open_lead = open_leads[0]
                linked_existing = True
                if len(open_leads) > 1:
                    other = open_leads[1]
                    dup_contact = getattr(other, 'source_contact', None)
                    flags.append('possible_duplicate')
            else:
                unconverted = Contact.objects.filter(email__iexact=email, lead__isnull=True).order_by('-created_at').first()
                if unconverted:
                    contact = unconverted
                    linked_existing = True
                else:
                    cust = Customer.objects.filter(email__iexact=email).order_by('-created_at').first()
                    if cust:
                        matched_closed_customer = True
                        linked_existing = True
                    else:
                        closed_lead = (
                            Lead.objects.select_related('stage')
                            .filter(email__iexact=email, stage__slug__in=['won', 'lost'])
                            .order_by('-updated_at', '-id')
                            .first()
                        )
                        if closed_lead:
                            matched_closed_customer = (closed_lead.stage.slug == 'won')
                            linked_existing = True

        if matched_open_lead:
            contact = getattr(matched_open_lead, 'source_contact', None)
            if not contact:
                contact = Contact.objects.create(
                    name=name or matched_open_lead.name or email or 'Website Visitor',
                    email=email or matched_open_lead.email,
                    phone=phone or matched_open_lead.phone,
                    company_name=company or matched_open_lead.company_name,
                    source=matched_open_lead.source or _get_source_for_payload(payload.get('first_capture_method'), mode),
                    lead=matched_open_lead,
                    converted_at=matched_open_lead.created_at,
                )
        elif not linked_existing or matched_closed_customer or (linked_existing and 'contact' not in locals()):
            # Create new contact when unmatched, customer, or closed lead
            if not linked_existing:
                dup_contact = _find_possible_duplicate_contact(email, phone)
                if dup_contact:
                    flags.append('possible_duplicate')
            contact = Contact.objects.create(
                name=name or email or 'Website Visitor',
                email=email or None,
                phone=phone if (email_verified or not linked_existing) else '',
                company_name=company if (email_verified or not linked_existing) else '',
                source=_get_source_for_payload(payload.get('first_capture_method'), mode),
            )
            created_contact = True
            created_items.append('contact')
            if dry_run:
                flags.append('would_create_contact')
        else:
            if dry_run:
                flags.append('would_link')

        if dry_run and linked_existing and 'would_link' not in flags:
            flags.append('would_link')

        profile = WebsiteProfile.objects.create(
            website_lead_id=website_lead_id,
            contact=contact,
            lead=matched_open_lead,
            classification=classification,
            classification_reason=(payload.get('classification_reason') or '')[:200],
            email_verified=email_verified,
            auth_method=(payload.get('auth_method') or '')[:10],
            first_capture_method=(payload.get('first_capture_method') or '')[:20],
            last_capture_method=(payload.get('last_capture_method') or '')[:20],
            website_updated_at=updated_at,
            possible_duplicate_of=dup_contact,
        )
        created_items.append('profile')
    else:
        contact = profile.contact
        if profile.classification != classification:
            old_class = profile.classification
            profile.classification = classification
            if profile.lead_id:
                ActivityLog.objects.create(
                    entity_type=ActivityLog.EntityType.LEAD,
                    entity_id=str(profile.lead_id),
                    action=ActivityLog.ActionType.WEBSITE_TYPE_CHANGED,
                    old_value={'classification': old_class},
                    new_value={'classification': classification},
                    notes=f"Website lead classification changed from {old_class} to {classification}",
                )

    # Step 5: Lead decision (D2 & D4)
    enquiries_payload = payload.get('enquiries') or []
    lead_kinds = set(getattr(settings, 'WEBSITE_SYNC_LEAD_KINDS', ['contact_enquiry', 'demo_request', 'calendar_booking']))
    has_unseen_lead_enquiry = any(
        (enq.get('kind') in lead_kinds)
        and enq.get('external_id')
        and not WebsiteInquiry.objects.filter(external_id=str(enq.get('external_id'))[:64]).exists()
        for enq in enquiries_payload
    )
    create_for_genuine = getattr(settings, 'WEBSITE_SYNC_CREATE_LEAD_FOR_GENUINE', True) and classification == WebsiteProfile.Classification.GENUINE
    needs_lead = has_unseen_lead_enquiry or create_for_genuine

    current_lead = profile.lead
    created_lead = False
    if needs_lead and (current_lead is None or _is_closed_lead(current_lead)):
        all_product_codes = list(payload.get('products_interest') or [])
        for enq in enquiries_payload:
            all_product_codes.extend(enq.get('products') or [])
        resolved_products = _resolve_products(all_product_codes)
        first_product = resolved_products[0] if resolved_products else None
        pipeline, stage = _resolve_pipeline_and_stage(first_product)

        lead_type = Lead.LeadType.EXISTING_CUSTOMER if (
            matched_closed_customer or (current_lead and current_lead.stage and current_lead.stage.slug == 'won')
        ) else Lead.LeadType.INBOUND

        run_tasks = True
        if mode == 'history':
            go_live_str = getattr(settings, 'WEBSITE_SYNC_GO_LIVE_DATE', '')
            if go_live_str:
                go_live_dt = _parse_dt(go_live_str) or parse_date(go_live_str)
                lead_created_dt = _parse_dt(payload.get('created_at')) or updated_at
                if go_live_dt and lead_created_dt:
                    cmp_go_live = go_live_dt if isinstance(go_live_dt, datetime) else timezone.make_aware(datetime.combine(go_live_dt, datetime.min.time()), timezone.utc)
                    if lead_created_dt < cmp_go_live:
                        run_tasks = False

        source = _get_source_for_payload(payload.get('first_capture_method'), mode)
        lead_name = contact.name or name or email or 'Website Lead'
        current_lead = Lead(
            name=lead_name,
            email=contact.email or email or None,
            phone=contact.phone or phone or '',
            company_name=contact.company_name or company or '',
            source=source,
            pipeline=pipeline,
            stage=stage,
            lead_type=lead_type,
        )
        if not run_tasks:
            current_lead._skip_stage_tasks = True
        current_lead.save()
        created_lead = True
        created_items.append('lead')
        if dry_run:
            flags.append('would_create_lead')

        # Link Contact.lead only if not already linked (D4 preserves Contact.lead on first lead)
        if contact.lead_id is None:
            contact.lead = current_lead
            contact.converted_at = timezone.now()
            contact.save(update_fields=['lead', 'converted_at', 'updated_at'])

        profile.lead = current_lead

        assign_lead_to_salesman(
            current_lead,
            channel='web_to_lead',
            product=first_product,
            notify=(mode == 'live' and not dry_run),
        )

        if run_tasks and stage:
            execute_stage_task_automations(current_lead, stage)

        ActivityLog.objects.create(
            entity_type=ActivityLog.EntityType.LEAD,
            entity_id=str(current_lead.id),
            action=ActivityLog.ActionType.WEBSITE_LEAD_CAPTURED,
            new_value={'website_lead_id': website_lead_id, 'lead_type': lead_type},
            notes='Website lead created via entaura.ai sync',
        )

    # Step 6: Field updates (respecting verified-email guard & never overwriting user-typed fields)
    can_enrich = email_verified or not linked_existing
    if can_enrich:
        contact_dirty = []
        if not contact.phone and phone:
            contact.phone = phone
            contact_dirty.append('phone')
        if not contact.company_name and company:
            contact.company_name = company
            contact_dirty.append('company_name')
        if contact_dirty:
            contact.save(update_fields=contact_dirty + ['updated_at'])

        if current_lead:
            lead_dirty = []
            if not current_lead.phone and phone:
                current_lead.phone = phone
                lead_dirty.append('phone')
            if not current_lead.company_name and company:
                current_lead.company_name = company
                lead_dirty.append('company_name')
            vertical = (payload.get('vertical') or '').strip()
            if not current_lead.industry and vertical:
                current_lead.industry = vertical[:100]
                lead_dirty.append('industry')
            raw_size = (payload.get('business_size') or '').strip()
            mapped_size = COMPANY_SIZE_MAP.get(raw_size.lower(), '')
            if not current_lead.company_size and mapped_size:
                current_lead.company_size = mapped_size
                lead_dirty.append('company_size')
            country_src = (payload.get('country_source') or '').strip().lower()
            country = (payload.get('country') or '').strip()
            if not current_lead.country and country and country_src in ('phone', 'chat'):
                current_lead.country = country[:100]
                lead_dirty.append('country')
            if created_lead and not current_lead.customer_requirements:
                reqs = _format_chat_requirements(payload.get('chat_answers') or {})
                if reqs:
                    current_lead.customer_requirements = reqs
                    lead_dirty.append('customer_requirements')
            if lead_dirty:
                current_lead.save(update_fields=lead_dirty + ['updated_at'])

            # LeadProduct for products_interest + new enquiries' products
            prod_codes = list(payload.get('products_interest') or [])
            for enq in enquiries_payload:
                prod_codes.extend(enq.get('products') or [])
            for prod in _resolve_products(prod_codes):
                LeadProduct.objects.get_or_create(
                    lead=current_lead,
                    product=prod,
                    defaults={'quantity': 1, 'unit_price': prod.unit_price},
                )

    # Profile fields & touch
    _apply_touch(profile, 'first', payload.get('first_touch') or {})
    _apply_touch(profile, 'latest', payload.get('latest_touch') or {})

    profile.classification_reason = (payload.get('classification_reason') or '')[:200]
    profile.email_verified = email_verified
    if payload.get('auth_method'):
        profile.auth_method = str(payload['auth_method'])[:10]
    if payload.get('first_capture_method') and not profile.first_capture_method:
        profile.first_capture_method = str(payload['first_capture_method'])[:20]
    if payload.get('last_capture_method'):
        profile.last_capture_method = str(payload['last_capture_method'])[:20]
    if 'products_interest' in payload:
        profile.products_interest = payload.get('products_interest') or []
    if 'products_viewed' in payload:
        profile.products_viewed = payload.get('products_viewed') or []
    if 'chat_answers' in payload:
        profile.chat_answers = payload.get('chat_answers') or {}
    if payload.get('business_size') is not None:
        profile.company_size_raw = str(payload.get('business_size') or '')[:40]
    if payload.get('country_source') is not None:
        profile.country_source = str(payload.get('country_source') or '')[:20]
    if payload.get('time_zone') is not None:
        profile.time_zone = str(payload.get('time_zone') or '')[:64]
    if 'updates_opt_in' in payload:
        profile.updates_opt_in = bool(payload.get('updates_opt_in'))
    if 'updates_opt_in_at' in payload:
        profile.updates_opt_in_at = _parse_dt(payload.get('updates_opt_in_at'))
    if 'whatsapp_ok' in payload:
        profile.whatsapp_ok = bool(payload.get('whatsapp_ok'))
    if 'submissions' in payload and payload.get('submissions') is not None:
        profile.submissions = int(payload['submissions'])
    if 'sign_in_count' in payload and payload.get('sign_in_count') is not None:
        profile.sign_in_count = int(payload['sign_in_count'])
    if payload.get('created_at'):
        profile.website_created_at = _parse_dt(payload.get('created_at'))
    if payload.get('last_sign_in_at'):
        profile.last_sign_in_at = _parse_dt(payload.get('last_sign_in_at'))
    if payload.get('last_activity_at'):
        profile.last_activity_at = _parse_dt(payload.get('last_activity_at'))
    profile.website_updated_at = updated_at
    profile.save()

    # Step 7: Enquiries, Activities & Question note
    new_inquiries = _create_enquiries_and_activities(
        payload, profile, contact, current_lead,
        email_verified=email_verified, linked_existing=linked_existing, created_items=created_items,
    )

    question = (payload.get('question') or '').strip()
    if current_lead and question:
        q_note = f"Website question: {question}"
        if not LeadNote.objects.filter(lead=current_lead, note_text=q_note).exists():
            LeadNote.objects.create(
                lead=current_lead,
                note_type=LeadNote.NoteType.GENERAL,
                note_text=q_note,
            )

    # Step 9: Notify in live mode only
    if mode == 'live' and not dry_run:
        _notify_website_activity(current_lead, created_lead=created_lead, new_inquiries=new_inquiries)

    if 'profile' in created_items or created_contact or created_lead:
        status_str = 'created'
    elif created_items or not linked_existing or True:
        status_str = 'updated'

    return {
        'website_lead_id': website_lead_id,
        'status': status_str,
        'contact_id': contact.id,
        'lead_id': current_lead.id if current_lead else None,
        'created': created_items,
        'flags': flags,
    }

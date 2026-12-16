import logging
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsManagerOrAdmin
from contacts.models import Contact
from django.db.models import Q
from django.shortcuts import get_object_or_404
from leads.permissions import can_manage_leads, is_partner_user, scope_leads
from .models import Lead, WebsiteInquiry, WebsiteProfile, WebsiteSyncState
from .services.website_sync import _email_domain, _handle_deletion, apply_person

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 1024 * 1024  # 1 MB


class WebsiteSyncThrottle(AnonRateThrottle):
    scope = 'website_sync'


@method_decorator(csrf_exempt, name='dispatch')
class WebsiteSyncView(APIView):
    """Server-to-server batch sync endpoint for entaura.ai website leads."""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [WebsiteSyncThrottle]

    def post(self, request):
        raw_secret = (request.headers.get('X-Webhook-Secret') or '').strip()
        state = WebsiteSyncState.get_solo()

        if not raw_secret or not state.secret_hash:
            return Response({'detail': 'Missing or invalid webhook secret.'}, status=status.HTTP_401_UNAUTHORIZED)

        incoming_hash = WebsiteSyncState.hash_secret(raw_secret)
        if not constant_time_compare(incoming_hash, state.secret_hash):
            return Response({'detail': 'Missing or invalid webhook secret.'}, status=status.HTTP_401_UNAUTHORIZED)

        if not state.enabled:
            return Response({'detail': 'Website sync is currently disabled.'}, status=status.HTTP_403_FORBIDDEN)

        content_length = request.META.get('CONTENT_LENGTH')
        try:
            if content_length and int(content_length) > MAX_BODY_BYTES:
                return Response({'detail': 'Payload exceeds 1 MB limit.'}, status=status.HTTP_400_BAD_REQUEST)
        except (TypeError, ValueError):
            return Response({'detail': 'Invalid Content-Length.'}, status=status.HTTP_400_BAD_REQUEST)

        if len(request.body or b'') > MAX_BODY_BYTES:
            return Response({'detail': 'Payload exceeds 1 MB limit.'}, status=status.HTTP_400_BAD_REQUEST)

        data = request.data
        if not isinstance(data, dict):
            return Response({'detail': 'Expected a JSON object.'}, status=status.HTTP_400_BAD_REQUEST)

        people = data.get('people')
        if not isinstance(people, list):
            return Response({'detail': '"people" must be a list.'}, status=status.HTTP_400_BAD_REQUEST)

        max_batch = getattr(settings, 'WEBSITE_SYNC_MAX_BATCH', 50)
        if len(people) > max_batch:
            return Response(
                {'detail': f'Batch size {len(people)} exceeds maximum of {max_batch}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        mode = str(data.get('mode') or 'live').strip().lower()
        if mode not in ('live', 'test', 'history'):
            return Response({'detail': 'Invalid mode. Must be live, test, or history.'}, status=status.HTTP_400_BAD_REQUEST)

        dry_run = str(request.query_params.get('dry_run', '')).lower() in ('1', 'true', 'yes')

        results = []
        had_error = False
        last_error_code = ''
        for person in people:
            wid = person.get('website_lead_id') if isinstance(person, dict) else None
            if not isinstance(person, dict):
                had_error = True
                last_error_code = 'invalid_person_object'
                results.append({
                    'website_lead_id': None,
                    'status': 'error',
                    'code': 'invalid_person_object',
                    'contact_id': None,
                    'lead_id': None,
                    'created': [],
                    'flags': [],
                })
                continue

            try:
                res = apply_person(person, mode=mode, dry_run=dry_run)
                if res.get('status') == 'error':
                    had_error = True
                    last_error_code = res.get('code', 'validation_error')
                logger.info('website_sync website_lead_id=%s status=%s', res.get('website_lead_id'), res.get('status'))
                results.append(res)
            except Exception as exc:
                had_error = True
                last_error_code = exc.__class__.__name__
                logger.warning('website_sync website_lead_id=%s status=error code=%s', wid, last_error_code)
                results.append({
                    'website_lead_id': str(wid) if wid else None,
                    'status': 'error',
                    'code': last_error_code,
                    'contact_id': None,
                    'lead_id': None,
                    'created': [],
                    'flags': [],
                })

        if not dry_run:
            now = timezone.now()
            cutoff = now - timedelta(hours=24)
            state.rows_received_24h = WebsiteProfile.objects.filter(synced_at__gte=cutoff).count()
            if had_error:
                state.last_error_at = now
                state.last_error = f"Last batch reported error code: {last_error_code}"
            else:
                state.last_success_at = now
            state.save(update_fields=['rows_received_24h', 'last_success_at', 'last_error_at', 'last_error'])

        return Response({'results': results}, status=status.HTTP_200_OK)


class WebsiteSyncSettingsView(APIView):
    """Admin/Manager view to read or toggle website sync configuration."""

    permission_classes = [IsManagerOrAdmin]

    def _serialize(self, state: WebsiteSyncState) -> dict:
        return {
            'enabled': state.enabled,
            'secret_preview': state.secret_preview,
            'secret_rotated_at': state.secret_rotated_at,
            'last_success_at': state.last_success_at,
            'last_error_at': state.last_error_at,
            'last_error': state.last_error,
            'rows_received_24h': state.rows_received_24h,
        }

    def get(self, request):
        state = WebsiteSyncState.get_solo()
        return Response(self._serialize(state), status=status.HTTP_200_OK)

    def patch(self, request):
        state = WebsiteSyncState.get_solo()
        if 'enabled' in request.data:
            state.enabled = bool(request.data['enabled'])
            state.save(update_fields=['enabled'])
        return Response(self._serialize(state), status=status.HTTP_200_OK)


class WebsiteSyncRegenerateSecretView(APIView):
    """Admin/Manager endpoint to rotate the website sync X-Webhook-Secret (shown once)."""

    permission_classes = [IsManagerOrAdmin]

    def post(self, request):
        state = WebsiteSyncState.get_solo()
        raw_secret = state.generate_secret(save=True)
        return Response(
            {
                'secret': raw_secret,
                'secret_preview': state.secret_preview,
                'secret_rotated_at': state.secret_rotated_at,
            },
            status=status.HTTP_200_OK,
        )


def build_lead_website_payload(lead: Lead) -> dict:
    """Build payload for GET /api/leads/{id}/website/."""
    profile = lead.website_profiles.select_related('contact', 'possible_duplicate_of').first()
    if not profile:
        # Check if enquiries exist directly on the lead
        inqs = WebsiteInquiry.objects.filter(lead=lead).select_related('handled_by').order_by('-occurred_at', '-created_at')
    else:
        inqs = WebsiteInquiry.objects.filter(
            Q(profile=profile) | Q(lead=lead)
        ).select_related('handled_by').distinct().order_by('-occurred_at', '-created_at')

    profile_data = None
    leads_sharing = []
    colleagues = []
    possible_dup = None

    if profile:
        profile_data = {
            'id': profile.id,
            'website_lead_id': str(profile.website_lead_id),
            'classification': profile.classification,
            'classification_reason': profile.classification_reason,
            'email_verified': profile.email_verified,
            'auth_method': profile.auth_method,
            'first_capture_method': profile.first_capture_method,
            'last_capture_method': profile.last_capture_method,
            'first_touch': {
                'channel': profile.first_channel,
                'utm_source': profile.first_utm_source,
                'utm_medium': profile.first_utm_medium,
                'utm_campaign': profile.first_utm_campaign,
                'utm_term': profile.first_utm_term,
                'utm_content': profile.first_utm_content,
                'click_id': profile.first_click_id,
                'referrer_host': profile.first_referrer_host,
                'landing_page': profile.first_landing_page,
                'at': profile.first_touch_at,
            },
            'latest_touch': {
                'channel': profile.latest_channel,
                'utm_source': profile.latest_utm_source,
                'utm_medium': profile.latest_utm_medium,
                'utm_campaign': profile.latest_utm_campaign,
                'utm_term': profile.latest_utm_term,
                'utm_content': profile.latest_utm_content,
                'click_id': profile.latest_click_id,
                'referrer_host': profile.latest_referrer_host,
                'landing_page': profile.latest_landing_page,
                'at': profile.latest_touch_at,
            },
            'products_interest': profile.products_interest,
            'products_viewed': profile.products_viewed,
            'chat_answers': profile.chat_answers,
            'company_size_raw': profile.company_size_raw,
            'country_source': profile.country_source,
            'time_zone': profile.time_zone,
            'updates_opt_in': profile.updates_opt_in,
            'updates_opt_in_at': profile.updates_opt_in_at,
            'whatsapp_ok': profile.whatsapp_ok,
            'submissions': profile.submissions,
            'sign_in_count': profile.sign_in_count,
            'website_created_at': profile.website_created_at,
            'last_sign_in_at': profile.last_sign_in_at,
            'last_activity_at': profile.last_activity_at,
            'website_updated_at': profile.website_updated_at,
            'synced_at': profile.synced_at,
        }
        if profile.possible_duplicate_of:
            d = profile.possible_duplicate_of
            possible_dup = {
                'contact_id': d.id,
                'name': d.name,
                'email': d.email,
                'lead_id': d.lead_id,
            }

        sharing_ids = set(
            WebsiteInquiry.objects.filter(profile=profile, lead_id__isnull=False).values_list('lead_id', flat=True)
        )
        sharing_ids.add(lead.id)
        if profile.lead_id:
            sharing_ids.add(profile.lead_id)
        for l_obj in Lead.objects.filter(id__in=sharing_ids).select_related('stage').order_by('-created_at'):
            leads_sharing.append({
                'id': l_obj.id,
                'name': l_obj.name,
                'stage_name': l_obj.stage.name if l_obj.stage else None,
                'lead_type': l_obj.lead_type,
                'created_at': l_obj.created_at,
            })

        # D5: Others from this company (by company_name or non-public email domain)
        colleague_q = Q()
        comp = (lead.company_name or (profile.contact.company_name if profile.contact else '') or '').strip()
        if comp:
            colleague_q |= Q(company_name__iexact=comp)
        domain = _email_domain(lead.email or (profile.contact.email if profile.contact else '') or '')
        public_domains = set(getattr(settings, 'WEBSITE_SYNC_PUBLIC_EMAIL_DOMAINS', []))
        if domain and domain not in public_domains:
            colleague_q |= Q(email__iendswith=f'@{domain}')

        if colleague_q:
            col_qs = Contact.objects.filter(colleague_q).exclude(id=profile.contact_id).select_related('lead', 'lead__stage')[:10]
            for c in col_qs:
                colleagues.append({
                    'contact_id': c.id,
                    'name': c.name,
                    'email': c.email,
                    'company_name': c.company_name,
                    'lead_id': c.lead_id,
                    'lead_stage': c.lead.stage.name if c.lead and c.lead.stage else None,
                })

    enquiries_data = [
        {
            'id': inq.id,
            'external_id': inq.external_id,
            'kind': inq.kind,
            'subject': inq.subject,
            'message': inq.message,
            'interests': inq.interests,
            'products': inq.products,
            'page_url': inq.page_url,
            'touch': inq.touch,
            'website_status': inq.website_status,
            'meeting_at': inq.meeting_at,
            'handled': inq.handled,
            'handled_by_name': (inq.handled_by.get_full_name() or inq.handled_by.email) if inq.handled_by else None,
            'handled_at': inq.handled_at,
            'occurred_at': inq.occurred_at,
            'created_at': inq.created_at,
        }
        for inq in inqs
    ]

    return {
        'profile': profile_data,
        'enquiries': enquiries_data,
        'leads_sharing_profile': leads_sharing,
        'colleagues': colleagues,
        'possible_duplicate': possible_dup,
        'website_deleted_flag': lead.website_deleted_flag,
        'website_dashboard_url': getattr(settings, 'WEBSITE_DASHBOARD_URL', 'https://entaura.ai/dashboard'),
    }


class WebsiteInquiryHandledView(APIView):
    """Mark a website enquiry as handled by the current CRM user."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        if is_partner_user(request.user):
            return Response({'detail': 'Partner roles cannot access website data.'}, status=status.HTTP_403_FORBIDDEN)

        inquiry = get_object_or_404(WebsiteInquiry.objects.select_related('lead', 'contact'), pk=pk)
        if inquiry.lead_id:
            accessible = scope_leads(Lead.objects.filter(pk=inquiry.lead_id), request.user).exists()
            if not accessible:
                return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        elif not can_manage_leads(request.user):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        inquiry.handled = True
        inquiry.handled_by = request.user
        inquiry.handled_at = timezone.now()
        inquiry.save(update_fields=['handled', 'handled_by', 'handled_at'])
        return Response(
            {
                'id': inquiry.id,
                'handled': inquiry.handled,
                'handled_by_name': request.user.get_full_name() or request.user.email,
                'handled_at': inquiry.handled_at,
            },
            status=status.HTTP_200_OK,
        )

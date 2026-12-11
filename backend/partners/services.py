import logging
import re
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from activity.models import ActivityLog
from activity.services import log_activity
from leads.models import Lead, LeadSource, LeadStage, Pipeline
from leads.permissions import is_won_stage
from leads.services import execute_stage_task_automations
from notifications.models import Notification
from notifications.services import NotificationService
from products.models import LeadProduct

from .models import (
    DealRegistration,
    Partner,
    PartnerCommission,
    PartnerProduct,
)

User = get_user_model()
logger = logging.getLogger(__name__)


def normalize_phone(phone):
    """Strip non-digits and return normalized trailing phone digits (>= 7 digits)."""
    digits = re.sub(r'\D', '', str(phone or ''))
    if len(digits) < 7:
        return ''
    return digits[-10:] if len(digits) >= 10 else digits


def detect_deal_conflicts(deal_reg):
    """
    Check active CRM Leads and active non-expired DealRegistrations for potential conflicts:
    - Active Leads: normalized phone / case-insensitive email / company + product
    - Active non-expired DealRegistrations: same customer/email/phone + product + territory
    Returns (has_conflict: bool, conflict_details: dict).
    """
    now = timezone.now()
    cust_email = (deal_reg.customer_email or '').strip()
    cust_phone_norm = normalize_phone(deal_reg.customer_phone)
    cust_company = (deal_reg.customer_company or '').strip()
    cust_name = (deal_reg.customer_name or '').strip()
    reg_territory = (deal_reg.territory or '').strip().lower()

    lead_conflicts = []
    seen_lead_ids = set()

    active_leads = Lead.objects.exclude(stage__slug__in=['won', 'lost']).select_related(
        'stage', 'partner', 'assigned_to'
    ).prefetch_related('lead_products__product')

    # 1. Email & Company+Product lead queries
    q_filter = Q()
    if cust_email:
        q_filter |= Q(email__iexact=cust_email)
    if cust_company and deal_reg.product_id:
        q_filter |= Q(company_name__iexact=cust_company, lead_products__product_id=deal_reg.product_id)

    if q_filter:
        for lead in active_leads.filter(q_filter).distinct():
            reasons = []
            if cust_email and lead.email and lead.email.strip().lower() == cust_email.lower():
                reasons.append('Matching email')
            if (
                cust_company and deal_reg.product_id and lead.company_name
                and lead.company_name.strip().lower() == cust_company.lower()
                and any(lp.product_id == deal_reg.product_id for lp in lead.lead_products.all())
            ):
                reasons.append('Matching company & product')
            if reasons and lead.id not in seen_lead_ids:
                seen_lead_ids.add(lead.id)
                lead_conflicts.append({
                    'lead_id': lead.id,
                    'name': lead.name,
                    'company_name': lead.company_name or '',
                    'email': lead.email or '',
                    'phone': lead.phone or '',
                    'stage': lead.stage.name if lead.stage else '',
                    'partner_name': lead.partner.name if lead.partner else None,
                    'reason': ', '.join(reasons),
                })

    # 2. Normalized phone match across active leads
    if cust_phone_norm:
        phone_candidates = active_leads.filter(
            Q(phone__isnull=False) & ~Q(phone='') | Q(mobile_phone__isnull=False) & ~Q(mobile_phone='')
        )
        for lead in phone_candidates:
            if lead.id in seen_lead_ids:
                continue
            p1 = normalize_phone(lead.phone)
            p2 = normalize_phone(lead.mobile_phone)
            if cust_phone_norm in (p1, p2):
                seen_lead_ids.add(lead.id)
                lead_conflicts.append({
                    'lead_id': lead.id,
                    'name': lead.name,
                    'company_name': lead.company_name or '',
                    'email': lead.email or '',
                    'phone': lead.phone or lead.mobile_phone or '',
                    'stage': lead.stage.name if lead.stage else '',
                    'partner_name': lead.partner.name if lead.partner else None,
                    'reason': 'Matching phone number',
                })

    # 3. Active non-expired DealRegistrations (same customer/email/phone + product + territory)
    reg_conflicts = []
    active_reg_statuses = [
        DealRegistration.Status.SUBMITTED,
        DealRegistration.Status.CONFLICT_REVIEW,
        DealRegistration.Status.ACCEPTED,
        DealRegistration.Status.ACTIVE,
    ]
    other_regs = DealRegistration.objects.filter(
        status__in=active_reg_statuses,
        product_id=deal_reg.product_id,
    ).filter(
        Q(protection_expires_at__isnull=True) | Q(protection_expires_at__gt=now)
    ).select_related('partner', 'product')

    if deal_reg.pk:
        other_regs = other_regs.exclude(pk=deal_reg.pk)

    for other in other_regs:
        other_territory = (other.territory or '').strip().lower()
        if reg_territory and other_territory and reg_territory != other_territory:
            continue

        reasons = []
        if cust_email and other.customer_email and other.customer_email.strip().lower() == cust_email.lower():
            reasons.append('Matching email')
        if cust_phone_norm and normalize_phone(other.customer_phone) == cust_phone_norm:
            reasons.append('Matching phone')
        if cust_company and other.customer_company and other.customer_company.strip().lower() == cust_company.lower():
            reasons.append('Matching company')
        if cust_name and other.customer_name and other.customer_name.strip().lower() == cust_name.lower():
            reasons.append('Matching customer name')

        if reasons:
            reg_conflicts.append({
                'registration_id': other.id,
                'registration_code': other.registration_code,
                'partner_id': other.partner_id,
                'partner_name': other.partner.name,
                'customer_name': other.customer_name,
                'customer_company': other.customer_company,
                'territory': other.territory,
                'status': other.status,
                'reason': ', '.join(reasons) + ' + same product & territory',
            })

    has_conflict = bool(lead_conflicts or reg_conflicts)
    if not has_conflict:
        return False, {}

    summary_parts = []
    if lead_conflicts:
        summary_parts.append(f"{len(lead_conflicts)} active lead match(es)")
    if reg_conflicts:
        summary_parts.append(f"{len(reg_conflicts)} active deal registration match(es)")

    conflict_details = {
        'summary': 'Potential conflict detected: ' + ' and '.join(summary_parts),
        'lead_conflicts': lead_conflicts,
        'registration_conflicts': reg_conflicts,
    }
    return True, conflict_details


def notify_partner_managers_of_registration(deal_reg, actor=None):
    """Notify Partner Managers and Admins when a DealRegistration is submitted."""
    recipients = User.objects.filter(
        is_active=True,
    ).filter(
        Q(role__in=['ADMIN', 'PARTNER_MANAGER']) | Q(is_superuser=True)
    ).distinct()

    is_conflict = deal_reg.has_conflict
    title = (
        f"Deal Conflict Review: {deal_reg.registration_code}"
        if is_conflict
        else f"New Deal Registration: {deal_reg.registration_code}"
    )
    msg = (
        f"{deal_reg.partner.name} registered {deal_reg.customer_name} "
        f"({deal_reg.product.name}) — flagged for conflict review."
        if is_conflict
        else f"{deal_reg.partner.name} submitted deal registration for {deal_reg.customer_name} ({deal_reg.product.name})."
    )
    priority = Notification.Priority.HIGH if is_conflict else Notification.Priority.NORMAL

    for recipient in recipients:
        NotificationService.create_notification(
            recipient=recipient,
            notification_type=Notification.NotificationType.DUPLICATE_WARNING if is_conflict else Notification.NotificationType.SYSTEM,
            title=title,
            message=msg,
            entity_type='deal_registration',
            entity_id=deal_reg.id,
            action_url='/partners?tab=deal-registrations',
            actor=actor,
            priority=priority,
        )


def review_deal_registration(deal_reg, decision, actor, protection_days=90, review_notes='', assigned_to=None):
    """
    Accept or reject a DealRegistration.
    On ACCEPT: sets protection_expires_at, creates/links a Lead attributed to the Partner,
    attaches LeadProduct, routes into Pipeline.get_for_product(product), logs ActivityLog,
    and notifies submitting PartnerUser.
    """
    decision_norm = str(decision or '').strip().upper()
    if decision_norm in ('ACCEPT', 'ACCEPTED'):
        is_accept = True
    elif decision_norm in ('REJECT', 'REJECTED'):
        is_accept = False
    else:
        raise ValueError("Decision must be 'ACCEPT' or 'REJECT'.")

    with transaction.atomic():
        reg = DealRegistration.objects.select_for_update().select_related(
            'partner', 'product', 'submitted_by', 'lead'
        ).get(pk=deal_reg.pk)

        if reg.status not in (
            DealRegistration.Status.SUBMITTED,
            DealRegistration.Status.CONFLICT_REVIEW,
        ):
            raise ValueError(f"Deal registration in status '{reg.status}' cannot be reviewed.")

        now = timezone.now()
        reg.reviewed_by = actor
        reg.reviewed_at = now
        reg.review_notes = (review_notes or '').strip()

        if not is_accept:
            reg.status = DealRegistration.Status.REJECTED
            reg.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_notes', 'updated_at'])

            if reg.submitted_by and reg.submitted_by.is_active:
                NotificationService.create_notification(
                    recipient=reg.submitted_by,
                    notification_type=Notification.NotificationType.SYSTEM,
                    title=f"Deal Registration Rejected: {reg.registration_code}",
                    message=f"Your deal registration for {reg.customer_name} was rejected." + (
                        f" Notes: {reg.review_notes}" if reg.review_notes else ""
                    ),
                    entity_type='deal_registration',
                    entity_id=reg.id,
                    action_url='/partner-portal',
                    actor=actor,
                    priority=Notification.Priority.HIGH,
                )
            return reg

        # ACCEPT workflow
        days = max(1, int(protection_days or 90))
        reg.status = DealRegistration.Status.ACCEPTED
        reg.protection_expires_at = now + timedelta(days=days)

        partner_source, _ = LeadSource.objects.get_or_create(
            name='Partner',
            defaults={
                'description': 'Leads generated via Partner Deal Registrations',
                'is_active': True,
            },
        )
        target_pipeline = Pipeline.get_for_product(reg.product)
        initial_stage = (
            LeadStage.objects.filter(pipeline=target_pipeline, is_active=True, slug='new').first()
            or LeadStage.objects.filter(pipeline=target_pipeline, is_active=True)
            .exclude(slug__in=['won', 'lost'])
            .order_by('display_order', 'id')
            .first()
            or LeadStage.objects.filter(pipeline=target_pipeline).order_by('display_order', 'id').first()
        )

        lead = reg.lead
        if lead is None:
            assignee = assigned_to or reg.submitted_by or reg.partner.owner
            lead = Lead.objects.create(
                name=reg.customer_name,
                phone=reg.customer_phone or '',
                email=reg.customer_email or None,
                company_name=reg.customer_company or '',
                source=partner_source,
                pipeline=target_pipeline,
                stage=initial_stage,
                lead_type=Lead.LeadType.PARTNER,
                partner=reg.partner,
                expected_value=reg.expected_value,
                expected_close_date=reg.expected_close_date,
                customer_requirements=reg.evidence or '',
                assigned_to=assignee,
                created_by=reg.submitted_by or actor,
            )
        else:
            lead.partner = reg.partner
            lead.lead_type = Lead.LeadType.PARTNER
            if not lead.source_id:
                lead.source = partner_source
            if not lead.pipeline_id or (target_pipeline and lead.pipeline_id != target_pipeline.id):
                lead.pipeline = target_pipeline
            lead.save(update_fields=['partner', 'lead_type', 'source', 'pipeline', 'updated_at'])

        LeadProduct.objects.get_or_create(
            lead=lead,
            product=reg.product,
            defaults={
                'unit_price': reg.product.unit_price,
                'quantity': 1,
            },
        )

        reg.lead = lead
        reg.save(update_fields=[
            'status',
            'protection_expires_at',
            'lead',
            'reviewed_by',
            'reviewed_at',
            'review_notes',
            'updated_at',
        ])

        log_activity(
            entity_type=ActivityLog.EntityType.LEAD,
            entity_id=lead.id,
            action=ActivityLog.ActionType.LEAD_CREATED,
            new_value={
                'name': lead.name,
                'partner_id': reg.partner_id,
                'partner_name': reg.partner.name,
                'registration_code': reg.registration_code,
                'lead_type': lead.lead_type,
            },
            performed_by=actor,
            notes=f"Partner deal {reg.registration_code} ({reg.partner.name}) accepted and linked to Lead #{lead.id}",
        )

        if lead.stage:
            execute_stage_task_automations(
                lead=lead,
                new_stage=lead.stage,
                old_stage=None,
                actor=actor,
            )

        if reg.submitted_by and reg.submitted_by.is_active:
            NotificationService.create_notification(
                recipient=reg.submitted_by,
                notification_type=Notification.NotificationType.SYSTEM,
                title=f"Deal Registration Accepted: {reg.registration_code}",
                message=f"Your deal registration for {reg.customer_name} was accepted with {days}-day protection.",
                entity_type='lead',
                entity_id=lead.id,
                action_url=f"/leads/{lead.id}",
                actor=actor,
                priority=Notification.Priority.HIGH,
            )

        return reg


def create_partner_commission_for_won_lead(lead, actor=None):
    """
    When a partner-attributed Lead reaches Won, auto-create a PartnerCommission
    using PartnerProduct.commission_pct or Partner.default_commission_pct, avoiding duplicates.
    Also updates any linked DealRegistration status to CONVERTED.
    """
    if not lead or not getattr(lead, 'partner_id', None) or not is_won_stage(lead.stage):
        return None

    with transaction.atomic():
        # Mark any linked DealRegistration as CONVERTED
        DealRegistration.objects.filter(
            lead_id=lead.id,
            status__in=[
                DealRegistration.Status.SUBMITTED,
                DealRegistration.Status.CONFLICT_REVIEW,
                DealRegistration.Status.ACCEPTED,
                DealRegistration.Status.ACTIVE,
            ],
        ).update(status=DealRegistration.Status.CONVERTED)

        existing = PartnerCommission.objects.select_for_update().filter(
            partner_id=lead.partner_id,
            lead_id=lead.id,
        ).first()
        if existing:
            return existing

        partner = Partner.objects.filter(pk=lead.partner_id).first()
        if not partner:
            return None

        product = None
        reg = DealRegistration.objects.filter(lead_id=lead.id).select_related('product').first()
        if reg and reg.product_id:
            product = reg.product
        else:
            lp = lead.lead_products.select_related('product').first()
            if lp:
                product = lp.product

        commission_pct = partner.default_commission_pct
        if product:
            pp = PartnerProduct.objects.filter(partner=partner, product=product).first()
            if pp and pp.commission_pct is not None:
                commission_pct = pp.commission_pct

        deal_value = lead.expected_value or Decimal('0.00')
        if deal_value <= Decimal('0.00'):
            lp_sum = lead.lead_products.aggregate(total=Sum('total_price'))['total']
            if lp_sum:
                deal_value = lp_sum

        commission_amount = (
            Decimal(deal_value) * Decimal(commission_pct) / Decimal('100.00')
        ).quantize(Decimal('0.01'))

        commission = PartnerCommission.objects.create(
            partner=partner,
            lead=lead,
            product=product,
            deal_value=deal_value,
            commission_pct=commission_pct,
            commission_amount=commission_amount,
            status=PartnerCommission.Status.ESTIMATED,
            notes=f"Auto-generated on Won Lead #{lead.id} ({lead.name})",
        )
        return commission


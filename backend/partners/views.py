from decimal import Decimal

from django.db.models import Count, DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from leads.models import Lead

from .models import (
    DealRegistration,
    Partner,
    PartnerCertification,
    PartnerCommission,
    PartnerProduct,
    PartnerUser,
)
from .permissions import (
    DealRegistrationPermission,
    PartnerAdminOnlyActionPermission,
    PartnerManagementPermission,
    PartnerScopedReadOnlyOrManagerPermission,
    PartnerUserViewSetPermission,
    PortalSummaryPermission,
    get_partner_profile,
    is_partner_user,
)
from .serializers import (
    DealRegistrationReviewSerializer,
    DealRegistrationSerializer,
    PartnerCertificationSerializer,
    PartnerCommissionSerializer,
    PartnerProductSerializer,
    PartnerSerializer,
    PartnerUserSerializer,
)
from .services import (
    detect_deal_conflicts,
    notify_partner_managers_of_registration,
    review_deal_registration,
)


def _annotated_partners_queryset():
    pipeline_subq = (
        Lead.objects.filter(partner=OuterRef('pk'))
        .exclude(stage__slug='lost')
        .values('partner')
        .annotate(total=Sum('expected_value'))
        .values('total')[:1]
    )
    return Partner.objects.select_related('owner', 'created_by').annotate(
        users_count=Count('partner_users', distinct=True),
        products_count=Count('partner_products', distinct=True),
        leads_count=Count('leads', distinct=True),
        deal_registrations_count=Count('deal_registrations', distinct=True),
        pipeline_value=Coalesce(
            Subquery(pipeline_subq, output_field=DecimalField(max_digits=14, decimal_places=2)),
            Value(Decimal('0.00')),
        ),
    )


class PartnerViewSet(viewsets.ModelViewSet):
    """
    Partner organisation management:
    - CRUD for ADMIN / MANAGER / PARTNER_MANAGER
    - Read-only scoped to own partner for PARTNER_USER
    - GET /api/partners/dashboard/
    - POST /api/partners/{id}/transition-status/
    """
    serializer_class = PartnerSerializer
    permission_classes = [PartnerManagementPermission]
    filterset_fields = ['partner_type', 'status', 'territory', 'country', 'owner']
    search_fields = ['name', 'code', 'territory', 'country', 'city', 'primary_contact_name', 'primary_contact_email']
    ordering_fields = ['created_at', 'name', 'code', 'status', 'default_commission_pct']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = _annotated_partners_queryset()
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return qs.none()
            return qs.filter(pk=pu.partner_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(
        detail=False,
        methods=['get'],
        url_path='dashboard',
        permission_classes=[PartnerAdminOnlyActionPermission],
    )
    def dashboard(self, request):
        partners_qs = Partner.objects.all()
        total_partners = partners_qs.count()
        active_partners = partners_qs.filter(
            status__in=[Partner.Status.ACTIVE, Partner.Status.AUTHORISED]
        ).count()

        status_breakdown = {}
        for st_key, _ in Partner.Status.choices:
            status_breakdown[st_key] = partners_qs.filter(status=st_key).count()

        regs_qs = DealRegistration.objects.all()
        pending_deal_registrations = regs_qs.filter(
            status__in=[DealRegistration.Status.SUBMITTED, DealRegistration.Status.CONFLICT_REVIEW]
        ).count()
        conflict_alerts = regs_qs.filter(
            status=DealRegistration.Status.CONFLICT_REVIEW
        ).count()
        accepted_deal_registrations = regs_qs.filter(
            status__in=[DealRegistration.Status.ACCEPTED, DealRegistration.Status.ACTIVE, DealRegistration.Status.CONVERTED]
        ).count()

        partner_leads = Lead.objects.filter(partner__isnull=False)
        partner_leads_count = partner_leads.count()
        partner_won_leads = partner_leads.filter(Q(stage__slug='won') | Q(stage__name__iexact='won'))
        partner_won_leads_count = partner_won_leads.count()
        partner_pipeline_value = (
            partner_leads.exclude(stage__slug='lost').aggregate(s=Sum('expected_value'))['s']
            or Decimal('0.00')
        )
        partner_won_value = partner_won_leads.aggregate(s=Sum('expected_value'))['s'] or Decimal('0.00')

        comm_qs = PartnerCommission.objects.exclude(status=PartnerCommission.Status.CANCELLED)
        comm_estimated = comm_qs.filter(status=PartnerCommission.Status.ESTIMATED).aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
        comm_approved = comm_qs.filter(status=PartnerCommission.Status.APPROVED).aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
        comm_paid = comm_qs.filter(status=PartnerCommission.Status.PAID).aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
        total_commissions = comm_estimated + comm_approved + comm_paid

        top_partners = []
        for p in _annotated_partners_queryset().order_by('-pipeline_value', '-leads_count')[:5]:
            top_partners.append({
                'id': p.id,
                'name': p.name,
                'code': p.code,
                'status': p.status,
                'partner_type': p.partner_type,
                'leads_count': p.leads_count,
                'deal_registrations_count': p.deal_registrations_count,
                'pipeline_value': float(p.pipeline_value or 0),
            })

        return Response({
            'success': True,
            'data': {
                'total_partners': total_partners,
                'active_partners': active_partners,
                'status_breakdown': status_breakdown,
                'pending_deal_registrations': pending_deal_registrations,
                'conflict_alerts': conflict_alerts,
                'accepted_deal_registrations': accepted_deal_registrations,
                'partner_leads_count': partner_leads_count,
                'partner_won_leads_count': partner_won_leads_count,
                'partner_pipeline_value': float(partner_pipeline_value),
                'partner_won_value': float(partner_won_value),
                'commission_estimated': float(comm_estimated),
                'commission_approved': float(comm_approved),
                'commission_paid': float(comm_paid),
                'total_commissions': float(total_commissions),
                'top_partners': top_partners,
            },
        })

    @action(
        detail=True,
        methods=['post'],
        url_path='transition-status',
        permission_classes=[PartnerAdminOnlyActionPermission],
    )
    def transition_status(self, request, pk=None):
        partner = self.get_object()
        new_status = str(request.data.get('status') or '').strip().upper()
        valid_statuses = dict(Partner.Status.choices)
        if new_status not in valid_statuses:
            return Response(
                {
                    'success': False,
                    'message': f"Invalid status '{new_status}'. Must be one of: {', '.join(valid_statuses.keys())}.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        old_status = partner.status
        partner.status = new_status
        partner.save(update_fields=['status', 'updated_at'])

        fresh = _annotated_partners_queryset().get(pk=partner.pk)
        return Response({
            'success': True,
            'message': f"Partner '{partner.name}' status transitioned from {old_status} to {new_status}.",
            'data': PartnerSerializer(fresh).data,
        })


class PartnerUserViewSet(viewsets.ModelViewSet):
    """
    Manage PartnerUser accounts linked to Partner organisations.
    """
    serializer_class = PartnerUserSerializer
    permission_classes = [PartnerUserViewSetPermission]
    filterset_fields = ['partner', 'role', 'is_active']
    search_fields = ['user__email', 'user__first_name', 'user__last_name', 'partner__name', 'partner__code']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = PartnerUser.objects.select_related('partner', 'user').all()
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return qs.none()
            return qs.filter(partner_id=pu.partner_id)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            serializer.save(partner=pu.partner)
        else:
            if not serializer.validated_data.get('partner'):
                raise ValidationError({'partner': 'Partner is required.'})
            serializer.save()


class PartnerProductViewSet(viewsets.ModelViewSet):
    """
    Manage PartnerProduct authorisations (products, territories, commissions, validity).
    """
    serializer_class = PartnerProductSerializer
    permission_classes = [PartnerScopedReadOnlyOrManagerPermission]
    filterset_fields = ['partner', 'product', 'status', 'territory']
    search_fields = ['partner__name', 'partner__code', 'product__name', 'product__code', 'territory']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = PartnerProduct.objects.select_related('partner', 'product', 'authorised_by').all()
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return qs.none()
            return qs.filter(partner_id=pu.partner_id)
        return qs

    def perform_create(self, serializer):
        status_val = serializer.validated_data.get('status')
        kwargs = {}
        if status_val in (PartnerProduct.Status.AUTHORISED, PartnerProduct.Status.CERTIFIED):
            kwargs['authorised_by'] = self.request.user
        serializer.save(**kwargs)

    def perform_update(self, serializer):
        status_val = serializer.validated_data.get('status', serializer.instance.status)
        kwargs = {}
        if status_val in (PartnerProduct.Status.AUTHORISED, PartnerProduct.Status.CERTIFIED) and not serializer.instance.authorised_by_id:
            kwargs['authorised_by'] = self.request.user
        serializer.save(**kwargs)


class DealRegistrationViewSet(viewsets.ModelViewSet):
    """
    Partner Deal Registration submission, automated conflict check, and Partner Manager review.
    """
    serializer_class = DealRegistrationSerializer
    permission_classes = [DealRegistrationPermission]
    filterset_fields = ['partner', 'product', 'status', 'has_conflict', 'territory']
    search_fields = [
        'registration_code',
        'customer_name',
        'customer_company',
        'customer_email',
        'customer_phone',
        'partner__name',
        'product__name',
    ]
    ordering = ['-created_at']

    def get_queryset(self):
        qs = DealRegistration.objects.select_related(
            'partner', 'submitted_by', 'product', 'lead', 'lead__stage', 'reviewed_by'
        ).all()
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return qs.none()
            return qs.filter(partner_id=pu.partner_id)
        return qs

    def perform_create(self, serializer):
        reg = serializer.save(submitted_by=self.request.user)
        has_conflict, conflict_details = detect_deal_conflicts(reg)
        reg.has_conflict = has_conflict
        reg.conflict_details = conflict_details
        reg.status = (
            DealRegistration.Status.CONFLICT_REVIEW
            if has_conflict
            else DealRegistration.Status.SUBMITTED
        )
        reg.save(update_fields=['has_conflict', 'conflict_details', 'status', 'updated_at'])
        notify_partner_managers_of_registration(reg, actor=self.request.user)

    def perform_update(self, serializer):
        instance = self.get_object()
        if is_partner_user(self.request.user) and instance.status not in (
            DealRegistration.Status.SUBMITTED,
            DealRegistration.Status.CONFLICT_REVIEW,
        ):
            raise ValidationError('Only pending deal registrations can be updated.')

        reg = serializer.save()
        if reg.status in (DealRegistration.Status.SUBMITTED, DealRegistration.Status.CONFLICT_REVIEW):
            has_conflict, conflict_details = detect_deal_conflicts(reg)
            reg.has_conflict = has_conflict
            reg.conflict_details = conflict_details
            reg.status = (
                DealRegistration.Status.CONFLICT_REVIEW
                if has_conflict
                else DealRegistration.Status.SUBMITTED
            )
            reg.save(update_fields=['has_conflict', 'conflict_details', 'status', 'updated_at'])

    @action(
        detail=True,
        methods=['post'],
        url_path='review',
        permission_classes=[PartnerAdminOnlyActionPermission],
    )
    def review(self, request, pk=None):
        reg = self.get_object()
        serializer = DealRegistrationReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        try:
            updated = review_deal_registration(
                deal_reg=reg,
                decision=data['decision'],
                actor=request.user,
                protection_days=data.get('protection_days', 90),
                review_notes=data.get('review_notes', ''),
                assigned_to=data.get('assigned_to'),
            )
        except ValueError as exc:
            return Response(
                {'success': False, 'message': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            'success': True,
            'message': f"Deal registration {updated.registration_code} {updated.status.lower()}.",
            'data': DealRegistrationSerializer(updated).data,
        })


class PartnerCommissionViewSet(viewsets.ModelViewSet):
    """
    Partner commissions list/create + approve / mark-paid workflow.
    """
    serializer_class = PartnerCommissionSerializer
    permission_classes = [PartnerScopedReadOnlyOrManagerPermission]
    filterset_fields = ['partner', 'lead', 'product', 'status']
    search_fields = ['partner__name', 'partner__code', 'lead__name', 'lead__company_name', 'product__name']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = PartnerCommission.objects.select_related(
            'partner', 'lead', 'product', 'approved_by'
        ).all()
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return qs.none()
            return qs.filter(partner_id=pu.partner_id)
        return qs

    @action(
        detail=True,
        methods=['post'],
        url_path='approve',
        permission_classes=[PartnerAdminOnlyActionPermission],
    )
    def approve(self, request, pk=None):
        commission = self.get_object()
        if commission.status != PartnerCommission.Status.ESTIMATED:
            return Response(
                {
                    'success': False,
                    'message': f"Only ESTIMATED commissions can be approved (current status: {commission.status}).",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        commission.status = PartnerCommission.Status.APPROVED
        commission.approved_by = request.user
        commission.approved_at = timezone.now()
        notes = (request.data.get('notes') or '').strip()
        if notes:
            commission.notes = f"{commission.notes}\n{notes}".strip() if commission.notes else notes
        commission.save(update_fields=['status', 'approved_by', 'approved_at', 'notes', 'updated_at'])

        return Response({
            'success': True,
            'message': 'Commission approved.',
            'data': PartnerCommissionSerializer(commission).data,
        })

    @action(
        detail=True,
        methods=['post'],
        url_path='mark-paid',
        permission_classes=[PartnerAdminOnlyActionPermission],
    )
    def mark_paid(self, request, pk=None):
        commission = self.get_object()
        if commission.status != PartnerCommission.Status.APPROVED:
            return Response(
                {
                    'success': False,
                    'message': f"Only APPROVED commissions can be marked paid (current status: {commission.status}).",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        commission.status = PartnerCommission.Status.PAID
        commission.paid_at = timezone.now()
        notes = (request.data.get('notes') or '').strip()
        if notes:
            commission.notes = f"{commission.notes}\n{notes}".strip() if commission.notes else notes
        commission.save(update_fields=['status', 'paid_at', 'notes', 'updated_at'])

        return Response({
            'success': True,
            'message': 'Commission marked as paid.',
            'data': PartnerCommissionSerializer(commission).data,
        })


class PartnerCertificationViewSet(viewsets.ModelViewSet):
    """
    Partner product/enablement certifications.
    """
    serializer_class = PartnerCertificationSerializer
    permission_classes = [PartnerScopedReadOnlyOrManagerPermission]
    filterset_fields = ['partner', 'user', 'product', 'status']
    search_fields = ['title', 'partner__name', 'product__name', 'user__email']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = PartnerCertification.objects.select_related('partner', 'user', 'product').all()
        user = self.request.user
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return qs.none()
            return qs.filter(partner_id=pu.partner_id)
        return qs

    def perform_create(self, serializer):
        status_val = serializer.validated_data.get('status')
        kwargs = {}
        if status_val == PartnerCertification.Status.CERTIFIED and not serializer.validated_data.get('certified_at'):
            kwargs['certified_at'] = timezone.now()
        serializer.save(**kwargs)

    def perform_update(self, serializer):
        status_val = serializer.validated_data.get('status', serializer.instance.status)
        kwargs = {}
        if (
            status_val == PartnerCertification.Status.CERTIFIED
            and not serializer.validated_data.get('certified_at')
            and not serializer.instance.certified_at
        ):
            kwargs['certified_at'] = timezone.now()
        serializer.save(**kwargs)


class PartnerPortalSummaryView(APIView):
    """
    GET /api/partners/portal-summary/
    Scoped KPIs, authorised products, deal registrations, commissions, and certifications
    for the logged-in PARTNER_USER, or for a specific ?partner_id (or aggregate) for managers.
    """
    permission_classes = [PortalSummaryPermission]

    def get(self, request):
        user = request.user
        partner_id_param = request.query_params.get('partner_id')
        partner = None

        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return Response(
                    {'success': False, 'message': 'No active partner profile linked to this account.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if partner_id_param and str(partner_id_param) != str(pu.partner_id):
                return Response(
                    {'success': False, 'message': 'You cannot access another partner portal summary.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            partner = _annotated_partners_queryset().get(pk=pu.partner_id)
        elif partner_id_param:
            partner = _annotated_partners_queryset().filter(pk=partner_id_param).first()
            if not partner:
                return Response(
                    {'success': False, 'message': 'Partner not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

        if partner:
            regs_qs = DealRegistration.objects.filter(partner=partner)
            leads_qs = Lead.objects.filter(partner=partner)
            products_qs = PartnerProduct.objects.filter(partner=partner)
            comm_qs = PartnerCommission.objects.filter(partner=partner)
            certs_qs = PartnerCertification.objects.filter(partner=partner)
        else:
            regs_qs = DealRegistration.objects.all()
            leads_qs = Lead.objects.filter(partner__isnull=False)
            products_qs = PartnerProduct.objects.all()
            comm_qs = PartnerCommission.objects.all()
            certs_qs = PartnerCertification.objects.all()

        regs_qs = regs_qs.select_related('partner', 'submitted_by', 'product', 'lead', 'lead__stage', 'reviewed_by')
        products_qs = products_qs.select_related('partner', 'product', 'authorised_by')
        comm_qs = comm_qs.select_related('partner', 'lead', 'product', 'approved_by')
        certs_qs = certs_qs.select_related('partner', 'user', 'product')

        won_leads = leads_qs.filter(Q(stage__slug='won') | Q(stage__name__iexact='won'))
        pipeline_val = leads_qs.exclude(stage__slug='lost').aggregate(s=Sum('expected_value'))['s'] or Decimal('0.00')
        won_val = won_leads.aggregate(s=Sum('expected_value'))['s'] or Decimal('0.00')

        active_comm = comm_qs.exclude(status=PartnerCommission.Status.CANCELLED)
        comm_est = active_comm.filter(status=PartnerCommission.Status.ESTIMATED).aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
        comm_app = active_comm.filter(status=PartnerCommission.Status.APPROVED).aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')
        comm_paid = active_comm.filter(status=PartnerCommission.Status.PAID).aggregate(s=Sum('commission_amount'))['s'] or Decimal('0.00')

        kpis = {
            'total_registrations': regs_qs.count(),
            'submitted_registrations': regs_qs.filter(status=DealRegistration.Status.SUBMITTED).count(),
            'conflict_registrations': regs_qs.filter(status=DealRegistration.Status.CONFLICT_REVIEW).count(),
            'accepted_registrations': regs_qs.filter(
                status__in=[DealRegistration.Status.ACCEPTED, DealRegistration.Status.ACTIVE]
            ).count(),
            'rejected_registrations': regs_qs.filter(status=DealRegistration.Status.REJECTED).count(),
            'converted_registrations': regs_qs.filter(status=DealRegistration.Status.CONVERTED).count(),
            'total_leads': leads_qs.count(),
            'won_leads': won_leads.count(),
            'pipeline_value': float(pipeline_val),
            'won_value': float(won_val),
            'authorised_products_count': products_qs.filter(
                status__in=[PartnerProduct.Status.AUTHORISED, PartnerProduct.Status.CERTIFIED]
            ).count(),
            'certifications_count': certs_qs.count(),
            'certified_count': certs_qs.filter(status=PartnerCertification.Status.CERTIFIED).count(),
            'commission_estimated': float(comm_est),
            'commission_approved': float(comm_app),
            'commission_paid': float(comm_paid),
            'commission_total': float(comm_est + comm_app + comm_paid),
        }

        return Response({
            'success': True,
            'data': {
                'partner': PartnerSerializer(partner).data if partner else None,
                'kpis': kpis,
                'authorised_products': PartnerProductSerializer(products_qs[:50], many=True).data,
                'deal_registrations': DealRegistrationSerializer(regs_qs[:50], many=True).data,
                'commissions': PartnerCommissionSerializer(comm_qs[:50], many=True).data,
                'certifications': PartnerCertificationSerializer(certs_qs[:50], many=True).data,
            },
        })


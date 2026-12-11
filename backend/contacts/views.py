import django_filters
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from activity.models import ActivityLog
from activity.services import log_activity
from leads.models import Lead, LeadNote, LeadStage, Pipeline
from leads.permissions import can_manage_leads, can_win_lead, get_user_partner_id, is_partner_user, is_won_stage
from leads.services import execute_stage_task_automations
from products.models import LeadProduct
from .models import Contact
from .serializers import ContactSerializer


def scope_contacts(queryset, user):
    if not user or not user.is_authenticated or not user.is_active:
        return queryset.none()
    if can_manage_leads(user):
        return queryset
    if is_partner_user(user):
        partner_id = get_user_partner_id(user)
        return queryset.filter(lead__partner_id=partner_id) if partner_id else queryset.none()
    return queryset.filter(Q(assigned_to=user) | Q(created_by=user))


class ContactPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        if is_partner_user(request.user):
            return False
        return True

    def has_object_permission(self, request, view, obj):
        user = request.user
        if can_manage_leads(user):
            return True
        if is_partner_user(user):
            partner_id = get_user_partner_id(user)
            return bool(partner_id and request.method in permissions.SAFE_METHODS and obj.lead and obj.lead.partner_id == partner_id)
        is_owner = obj.assigned_to_id == user.id or obj.created_by_id == user.id
        if request.method == 'DELETE':
            return is_owner and obj.lead_id is None
        return is_owner


class ContactFilter(django_filters.FilterSet):
    converted = django_filters.BooleanFilter(field_name='lead', lookup_expr='isnull', exclude=True)
    source_id = django_filters.NumberFilter(field_name='source__id')
    assigned_to = django_filters.NumberFilter(field_name='assigned_to__id')

    class Meta:
        model = Contact
        fields = ['converted', 'source_id', 'assigned_to']


class ContactViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing pre-lead Contacts and converting them into Leads.
    """
    serializer_class = ContactSerializer
    permission_classes = [ContactPermission]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = ContactFilter
    search_fields = ['name', 'phone', 'email', 'company_name', 'lead_info', 'source__name']
    ordering_fields = ['created_at', 'name', 'company_name', 'converted_at']
    ordering = ['-created_at']

    def get_queryset(self):
        qs = Contact.objects.select_related(
            'source', 'lead', 'lead__stage', 'assigned_to', 'created_by'
        ).order_by('-created_at')
        return scope_contacts(qs, self.request.user)

    def perform_create(self, serializer):
        assigned_to = serializer.validated_data.get('assigned_to')
        if not assigned_to and not can_manage_leads(self.request.user):
            assigned_to = self.request.user
        serializer.save(created_by=self.request.user, assigned_to=assigned_to)

    @action(detail=True, methods=['post'], url_path='convert-to-lead')
    def convert_to_lead(self, request, pk=None):
        """
        Convert an unconverted Contact into an active CRM Lead.
        """
        contact = self.get_object()
        if contact.lead_id:
            return Response(
                {
                    'success': False,
                    'message': f'This contact has already been converted to Lead #{contact.lead_id}.',
                    'lead_id': contact.lead_id,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        stage_id = request.data.get('stage')
        target_stage = None
        if stage_id:
            target_stage = LeadStage.objects.filter(pk=stage_id, is_active=True).first()
            if not target_stage:
                return Response(
                    {'success': False, 'message': 'Selected stage is invalid or inactive.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if is_won_stage(target_stage) and not can_win_lead(request.user):
                return Response(
                    {'success': False, 'message': 'Only managers and admins can convert directly to Won.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            target_stage = (
                LeadStage.objects.filter(is_system=True, slug='new', is_active=True).first()
                or LeadStage.objects.filter(is_active=True).order_by('display_order', 'id').first()
            )

        priority = str(request.data.get('priority') or Lead.Priority.MEDIUM).upper()
        if priority not in dict(Lead.Priority.choices):
            priority = Lead.Priority.MEDIUM

        expected_value = request.data.get('expected_value') or 0
        assignee = contact.assigned_to or request.user

        with transaction.atomic():
            contact = Contact.objects.select_for_update().get(pk=contact.pk)
            if contact.lead_id:
                return Response(
                    {
                        'success': False,
                        'message': f'This contact has already been converted to Lead #{contact.lead_id}.',
                        'lead_id': contact.lead_id,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            lead = Lead.objects.create(
                name=contact.name,
                phone=contact.phone or '',
                email=contact.email or None,
                company_name=contact.company_name or '',
                source=contact.source,
                stage=target_stage,
                priority=priority,
                expected_value=expected_value,
                customer_requirements=contact.lead_info or '',
                assigned_to=assignee,
                created_by=request.user,
            )

            if contact.lead_info:
                LeadNote.objects.create(
                    lead=lead,
                    user=request.user,
                    note_type=LeadNote.NoteType.GENERAL,
                    note_text=f"Converted from Contact #{contact.id}. Lead info: {contact.lead_info}",
                )

            contact.lead = lead
            contact.converted_at = timezone.now()
            contact.save(update_fields=['lead', 'converted_at', 'updated_at'])

            chat_sessions = list(contact.website_chat_sessions.filter(lead__isnull=True).select_related('product'))
            if chat_sessions:
                contact.website_chat_sessions.filter(lead__isnull=True).update(lead=lead)
                first_product = next((cs.product for cs in chat_sessions if cs.product and cs.product.is_active), None)
                for cs in chat_sessions:
                    if cs.product and cs.product.is_active:
                        LeadProduct.objects.get_or_create(
                            lead=lead,
                            product=cs.product,
                            defaults={'unit_price': cs.product.unit_price, 'quantity': 1},
                        )
                if not stage_id and first_product:
                    custom_pipeline = Pipeline.get_for_product(first_product)
                    if custom_pipeline and custom_pipeline.id != lead.pipeline_id:
                        custom_stage = (
                            LeadStage.objects.filter(pipeline=custom_pipeline, slug='new', is_active=True).first()
                            or LeadStage.objects.filter(pipeline=custom_pipeline, is_active=True).order_by('display_order', 'id').first()
                        )
                        if custom_stage:
                            lead.pipeline = custom_pipeline
                            lead.stage = custom_stage
                            lead.save(update_fields=['pipeline', 'stage', 'updated_at'])

        if lead.stage:
            execute_stage_task_automations(
                lead=lead,
                new_stage=lead.stage,
                old_stage=None,
                actor=request.user,
            )

        log_activity(
            entity_type=ActivityLog.EntityType.LEAD,
            entity_id=lead.id,
            action=ActivityLog.ActionType.LEAD_CREATED,
            new_value={'name': lead.name, 'source_contact_id': contact.id},
            performed_by=request.user,
            notes=f"Lead created from Contact #{contact.id} ({contact.name})",
        )

        serializer = self.get_serializer(contact)
        return Response(
            {
                'success': True,
                'message': f"Contact '{contact.name}' converted to Lead #{lead.id}.",
                'lead_id': lead.id,
                'data': serializer.data,
            },
            status=status.HTTP_200_OK,
        )

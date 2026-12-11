from django.db.models import Q
from rest_framework.permissions import BasePermission, SAFE_METHODS


def get_user_partner_id(user):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    try:
        pu = user.partner_profile
        if pu and pu.is_active:
            return pu.partner_id
    except Exception:
        pass
    return None


def is_partner_user(user):
    return bool(
        user and user.is_authenticated and not user.is_superuser and user.role == 'PARTNER_USER'
    )


def can_manage_leads(user):
    return bool(user and user.is_authenticated and user.is_active and (
        user.is_superuser or user.role in ('ADMIN', 'MANAGER')
    ))


def scope_leads(queryset, user):
    if not user or not user.is_authenticated or not user.is_active:
        return queryset.none()
    if can_manage_leads(user):
        return queryset
    if user.role == 'PARTNER_MANAGER':
        return queryset.filter(Q(partner__isnull=False) | Q(assigned_to=user) | Q(created_by=user))
    if user.role == 'PARTNER_USER':
        partner_id = get_user_partner_id(user)
        if not partner_id:
            return queryset.none()
        return queryset.filter(partner_id=partner_id)
    return queryset.filter(Q(assigned_to=user) | Q(created_by=user))


def can_access_lead(user, lead):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if can_manage_leads(user):
        return True
    if user.role == 'PARTNER_MANAGER':
        return bool(lead.partner_id or user.pk in (lead.assigned_to_id, lead.created_by_id))
    if user.role == 'PARTNER_USER':
        partner_id = get_user_partner_id(user)
        return bool(partner_id and lead.partner_id == partner_id)
    return user.pk in (lead.assigned_to_id, lead.created_by_id)


def is_won_stage(stage):
    return stage and (stage.slug == 'won' or stage.name.casefold() == 'won')


def can_win_lead(user, lead):
    if not lead or not lead.stage or lead.stage.slug != 'qualified':
        return False
    if can_manage_leads(user):
        return True
    if user and user.is_authenticated and user.is_active and user.role == 'PARTNER_MANAGER' and lead.partner_id:
        return True
    return False


class LeadPermission(BasePermission):
    """
    Custom permission for Leads:
    - Admin: Full access
    - Manager: Full access across team
    - Executive:
        - Can create leads
        - Can view and edit only assigned leads or leads they created
        - Cannot delete leads
        - Cannot reassign leads
        - Cannot convert leads to customer
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return True

    def has_object_permission(self, request, view, obj):
        user = request.user
        if request.method == 'DELETE' and not (user.role == 'ADMIN' or user.is_superuser):
            return False
        return can_access_lead(user, obj)


class LeadSourcePermission(BasePermission):
    """
    Only Admin and Manager can manage lead sources.
    Executives have read-only access.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser


class PipelinePermission(BasePermission):
    """
    Pipeline Permissions:
    - Read (GET, HEAD, OPTIONS): Any authenticated user
    - Write/Modify/Delete/Clone: Admin only
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == 'ADMIN' or request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == 'ADMIN' or request.user.is_superuser


class LeadStagePermission(BasePermission):
    """
    Lead Stage Permissions:
    - Read (GET, HEAD, OPTIONS): Any authenticated user
    - Write/Modify/Delete/Reorder: Admin only (Manager and Executive cannot create/edit/delete/reorder)
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == 'ADMIN' or request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == 'ADMIN' or request.user.is_superuser



class StageTaskRulePermission(BasePermission):
    """
    Stage Task Automation Rule Permissions:
    - Read (GET, HEAD, OPTIONS): Any authenticated user
    - Write/Modify/Delete/Toggle: Admin and Manager (Executives cannot create/edit/delete rules)
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser


class CustomPropertyPermission(BasePermission):
    """
    Permissions for managing custom property definitions:
    - Read (GET, HEAD, OPTIONS): Any authenticated user
    - Write/Modify/Delete: Admin and Manager
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser


class LeadAssignmentPermission(BasePermission):
    """
    Permissions for configuring lead assignment:
    - Only Admin and Manager can view and configure lead assignment settings and rules.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role in ['ADMIN', 'MANAGER'] or request.user.is_superuser




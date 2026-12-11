from django.db.models import Q
from rest_framework.permissions import BasePermission


class ICPQuestionPermission(BasePermission):
    """Read for any authenticated user, configuration writes for Admin / Manager only."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in ['GET', 'HEAD', 'OPTIONS']:
            return True
        user = request.user
        return user.role in ['ADMIN', 'MANAGER'] or user.is_superuser

    def has_object_permission(self, request, view, obj):
        if request.method in ['GET', 'HEAD', 'OPTIONS']:
            return True
        user = request.user
        return user.role in ['ADMIN', 'MANAGER'] or user.is_superuser


class ICPScoringConfigPermission(BasePermission):
    """Thresholds are read by everyone and written by Admin / Manager only."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in ['GET', 'HEAD', 'OPTIONS']:
            return True
        user = request.user
        return user.role in ['ADMIN', 'MANAGER'] or user.is_superuser


class ICPQualificationPermission(BasePermission):
    """Sales users can run the test and read results for leads they own."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    @staticmethod
    def user_can_access_lead(user, lead):
        from leads.permissions import can_access_lead
        return can_access_lead(user, lead)

    def has_object_permission(self, request, view, obj):
        if not (request.user and request.user.is_authenticated):
            return False
        lead = obj.lead if hasattr(obj, 'lead') else obj
        return self.user_can_access_lead(request.user, lead)


def visible_leads(user):
    """Lead queryset scoped the same way as LeadViewSet.get_queryset."""
    from leads.models import Lead
    from leads.permissions import scope_leads
    return scope_leads(Lead.objects.all(), user)
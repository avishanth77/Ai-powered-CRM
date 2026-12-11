from rest_framework.permissions import BasePermission, SAFE_METHODS


def get_partner_profile(user):
    if not user or not user.is_authenticated:
        return None
    try:
        pu = user.partner_profile
        if pu and pu.is_active:
            return pu
    except Exception:
        pass
    return None


def is_partner_manager_or_admin(user):
    return bool(
        user and user.is_authenticated and (
            user.is_superuser or user.role in ('ADMIN', 'MANAGER', 'PARTNER_MANAGER')
        )
    )


def is_partner_user(user):
    return bool(
        user and user.is_authenticated and not user.is_superuser and user.role == 'PARTNER_USER'
    )


class PartnerManagementPermission(BasePermission):
    """
    - ADMIN / MANAGER / PARTNER_MANAGER: full CRUD & management actions.
    - PARTNER_USER: read-only access to own Partner record (object check enforced).
    - EXECUTIVE: forbidden (403).
    """
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user) and request.method in SAFE_METHODS:
            return get_partner_profile(user) is not None
        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user) and request.method in SAFE_METHODS:
            pu = get_partner_profile(user)
            return bool(pu and obj.pk == pu.partner_id)
        return False


class PartnerAdminOnlyActionPermission(BasePermission):
    """Restricted strictly to ADMIN / MANAGER / PARTNER_MANAGER."""
    def has_permission(self, request, view):
        return is_partner_manager_or_admin(request.user)


class PartnerUserViewSetPermission(BasePermission):
    """
    - ADMIN / MANAGER / PARTNER_MANAGER: full management.
    - PARTNER_USER with PARTNER_ADMIN role: manage users within own partner only.
    - PARTNER_USER with PARTNER_REP role: read-only within own partner.
    """
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu:
                return False
            if request.method in SAFE_METHODS:
                return True
            return pu.role == 'PARTNER_ADMIN'
        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user):
            pu = get_partner_profile(user)
            if not pu or obj.partner_id != pu.partner_id:
                return False
            if request.method in SAFE_METHODS:
                return True
            return pu.role == 'PARTNER_ADMIN'
        return False


class PartnerScopedReadOnlyOrManagerPermission(BasePermission):
    """
    For PartnerProduct, PartnerCommission, PartnerCertification:
    - ADMIN / MANAGER / PARTNER_MANAGER: full CRUD.
    - PARTNER_USER: read-only scoped to own partner.
    """
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user) and request.method in SAFE_METHODS:
            return get_partner_profile(user) is not None
        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user) and request.method in SAFE_METHODS:
            pu = get_partner_profile(user)
            return bool(pu and obj.partner_id == pu.partner_id)
        return False


class DealRegistrationPermission(BasePermission):
    """
    - ADMIN / MANAGER / PARTNER_MANAGER: full CRUD + review.
    - PARTNER_USER: list, retrieve, create, update own partner's registrations (no delete, no review).
    """
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user):
            if getattr(view, 'action', None) in ('destroy', 'review'):
                return False
            if request.method == 'DELETE':
                return False
            return get_partner_profile(user) is not None
        return False

    def has_object_permission(self, request, view, obj):
        user = request.user
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user):
            if request.method == 'DELETE' or getattr(view, 'action', None) == 'review':
                return False
            pu = get_partner_profile(user)
            return bool(pu and obj.partner_id == pu.partner_id)
        return False


class PortalSummaryPermission(BasePermission):
    """Allows ADMIN, MANAGER, PARTNER_MANAGER, and active PARTNER_USER."""
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if is_partner_manager_or_admin(user):
            return True
        if is_partner_user(user):
            return get_partner_profile(user) is not None
        return False


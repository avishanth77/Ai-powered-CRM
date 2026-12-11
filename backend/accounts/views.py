import logging
import secrets
import threading
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import generics, viewsets, status, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from django.middleware.csrf import get_token, CsrfViewMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_decode
from django.utils.encoding import force_str
from drf_spectacular.utils import extend_schema, OpenApiParameter

logger = logging.getLogger(__name__)

from .serializers import (
    CustomTokenObtainPairSerializer,
    UserSerializer,
    StaffDirectorySerializer,
    CurrentUserProfileSerializer,
    UserCreateSerializer,
    UserUpdateSerializer,
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer
)
from .permissions import IsAdmin, IsManagerOrAdmin, IsPartnerManagerOrAdmin, IsNotPartnerUser

User = get_user_model()


class LoginRateThrottle(AnonRateThrottle):
    scope = 'login'


class PasswordResetRateThrottle(AnonRateThrottle):
    scope = 'password_reset'


LOGIN_ATTEMPT_MAX = 5
LOGIN_LOCKOUT_TIMEOUT = 15 * 60  # 15 minutes


def get_login_attempt_key(identifier):
    clean = str(identifier).strip().lower()
    return f"login_attempts:{clean}"


def get_failed_login_attempts(identifier):
    return cache.get(get_login_attempt_key(identifier), 0)


def record_failed_login(identifier):
    key = get_login_attempt_key(identifier)
    attempts = cache.get(key, 0) + 1
    cache.set(key, attempts, timeout=LOGIN_LOCKOUT_TIMEOUT)
    return attempts


def clear_failed_login(identifier):
    cache.delete(get_login_attempt_key(identifier))


def is_login_locked(identifier):
    return get_failed_login_attempts(identifier) >= LOGIN_ATTEMPT_MAX


def dispatch_async_mail(subject, message, from_email, recipient_list):
    """Deliver email without blocking the HTTP request thread."""
    if getattr(settings, 'TESTING', False) or str(settings.EMAIL_BACKEND).endswith('locmem.EmailBackend'):
        try:
            send_mail(subject, message, from_email, recipient_list)
        except Exception as exc:
            logger.warning('Email delivery failed: %s', exc)
        return

    def _send():
        try:
            send_mail(subject, message, from_email, recipient_list)
        except Exception as exc:
            logger.warning('Async email delivery failed: %s', exc)

    thread = threading.Thread(target=_send, daemon=True)
    thread.start()


def set_refresh_cookie(response, refresh_token):
    max_age = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
    response.set_cookie(
        key=getattr(settings, 'AUTH_COOKIE_REFRESH', 'refresh_token'),
        value=str(refresh_token),
        max_age=max_age,
        httponly=getattr(settings, 'AUTH_COOKIE_HTTPONLY', True),
        secure=getattr(settings, 'AUTH_COOKIE_SECURE', not settings.DEBUG),
        samesite=getattr(settings, 'AUTH_COOKIE_SAMESITE', 'Lax'),
        path=getattr(settings, 'AUTH_COOKIE_PATH', '/'),
    )


def delete_refresh_cookie(response):
    response.delete_cookie(
        key=getattr(settings, 'AUTH_COOKIE_REFRESH', 'refresh_token'),
        path=getattr(settings, 'AUTH_COOKIE_PATH', '/'),
        samesite=getattr(settings, 'AUTH_COOKIE_SAMESITE', 'Lax'),
    )


def revoke_user_refresh_tokens(user):
    """Revoke all outstanding refresh tokens for a user upon password change or reset."""
    tokens = OutstandingToken.objects.filter(user=user)
    for ot in tokens:
        BlacklistedToken.objects.get_or_create(token=ot)


def enforce_csrf(request):
    """Check CSRF for cookie-based authentication requests."""
    class _CSRFCheck(CsrfViewMiddleware):
        def _reject(self, request, reason):
            return reason

    check = _CSRFCheck(lambda req: None)
    check.process_request(request)
    return check.process_view(request, None, (), {})


class CustomTokenObtainPairView(TokenObtainPairView):
    """Obtain JWT access & refresh token with user details and set HttpOnly refresh cookie."""
    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = [LoginRateThrottle]

    @extend_schema(responses={200: CustomTokenObtainPairSerializer})
    def post(self, request, *args, **kwargs):
        # Generate CSRF token for the session/cookies
        get_token(request)
        identifier = str(request.data.get('email') or request.data.get('username') or '').strip()
        if identifier and is_login_locked(identifier):
            return Response({
                'success': False,
                'message': 'Account temporarily locked due to too many failed login attempts. Please try again after 15 minutes.'
            }, status=status.HTTP_429_TOO_MANY_REQUESTS)

        try:
            response = super().post(request, *args, **kwargs)
        except Exception:
            if identifier:
                attempts = record_failed_login(identifier)
                if attempts >= LOGIN_ATTEMPT_MAX:
                    return Response({
                        'success': False,
                        'message': 'Account temporarily locked due to too many failed login attempts. Please try again after 15 minutes.'
                    }, status=status.HTTP_429_TOO_MANY_REQUESTS)
            raise

        if response.status_code == status.HTTP_200_OK:
            if identifier:
                clear_failed_login(identifier)
            refresh_token = response.data.get('refresh')
            custom_response = Response({
                'success': True,
                'message': 'Login successful',
                'data': response.data
            })
            if refresh_token:
                set_refresh_cookie(custom_response, refresh_token)
            return custom_response
        else:
            if identifier:
                attempts = record_failed_login(identifier)
                if attempts >= LOGIN_ATTEMPT_MAX:
                    return Response({
                        'success': False,
                        'message': 'Account temporarily locked due to too many failed login attempts. Please try again after 15 minutes.'
                    }, status=status.HTTP_429_TOO_MANY_REQUESTS)
        return response


class CustomTokenRefreshView(TokenRefreshView):
    """
    Refresh access token. Supports both request body and Secure HttpOnly cookie.
    Enforces CSRF controls when relying on cookie-based refresh tokens.
    """
    def post(self, request, *args, **kwargs):
        data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        using_cookie = False

        if not data.get('refresh'):
            cookie_token = request.COOKIES.get(getattr(settings, 'AUTH_COOKIE_REFRESH', 'refresh_token'))
            if cookie_token:
                reason = enforce_csrf(request)
                if reason:
                    return Response({
                        'detail': f'CSRF Failed: {reason}'
                    }, status=status.HTTP_403_FORBIDDEN)
                data['refresh'] = cookie_token
                using_cookie = True

        serializer = self.get_serializer(data=data)
        try:
            serializer.is_valid(raise_exception=True)
        except Exception as exc:
            err_data = getattr(exc, 'detail', {'detail': 'Token is invalid or expired'})
            resp = Response(err_data, status=status.HTTP_401_UNAUTHORIZED)
            if using_cookie or request.COOKIES.get(getattr(settings, 'AUTH_COOKIE_REFRESH', 'refresh_token')):
                delete_refresh_cookie(resp)
            return resp

        res_data = serializer.validated_data
        response = Response(res_data, status=status.HTTP_200_OK)

        new_refresh = res_data.get('refresh') or (data.get('refresh') if using_cookie else None)
        if new_refresh and (using_cookie or request.COOKIES.get(getattr(settings, 'AUTH_COOKIE_REFRESH', 'refresh_token'))):
            set_refresh_cookie(response, new_refresh)

        return response


class CurrentUserView(generics.RetrieveUpdateAPIView):
    """Retrieve or update currently logged in user profile (protected against privilege escalation)."""
    serializer_class = CurrentUserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object())
        return Response({
            'success': True,
            'data': serializer.data
        })


class LogoutView(APIView):
    """Logout endpoint - validates token ownership, blacklists refresh token, and clears cookie."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh') or request.COOKIES.get(
            getattr(settings, 'AUTH_COOKIE_REFRESH', 'refresh_token')
        )
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token_user_id = token.payload.get('user_id')
                if token_user_id is not None and str(token_user_id) != str(request.user.id):
                    return Response({
                        'success': False,
                        'message': 'Refresh token does not belong to the authenticated user.'
                    }, status=status.HTTP_400_BAD_REQUEST)
                token.blacklist()
            except Exception as exc:
                logger.warning('Failed to blacklist refresh token on logout for user %s: %s', request.user.id, exc)

        response = Response({
            'success': True,
            'message': 'Successfully logged out.'
        }, status=status.HTTP_200_OK)
        delete_refresh_cookie(response)
        return response


class UserViewSet(viewsets.ModelViewSet):
    """
    Manage system users.
    - List/Retrieve: Internal staff (ADMIN, MANAGER, PARTNER_MANAGER full details; EXECUTIVE minimal directory; PARTNER_USER blocked 403)
    - Create/Update/Delete:
      * ADMIN: any user role
      * MANAGER / PARTNER_MANAGER: PARTNER_USER accounts only
      * EXECUTIVE / PARTNER_USER: forbidden (403)
    """
    queryset = User.objects.select_related('partner_profile__partner').all().order_by('first_name', 'last_name')
    filterset_fields = ['role', 'is_active']
    search_fields = ['email', 'first_name', 'last_name', 'phone']

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsPartnerManagerOrAdmin()]
        return [IsNotPartnerUser()]

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return UserUpdateSerializer
        user = getattr(self.request, 'user', None)
        if user and not (user.is_superuser or user.role in ['ADMIN', 'MANAGER', 'PARTNER_MANAGER']):
            return StaffDirectorySerializer
        return UserSerializer

    def _is_full_admin(self, user):
        return bool(user and user.is_authenticated and (user.role == User.Role.ADMIN or user.is_superuser))

    def create(self, request, *args, **kwargs):
        if not self._is_full_admin(request.user):
            requested_role = request.data.get('role')
            if requested_role != User.Role.PARTNER_USER:
                return Response(
                    {'success': False, 'message': 'Only administrators can create internal CRM users.'},
                    status=status.HTTP_403_FORBIDDEN
                )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        if not self._is_full_admin(request.user):
            if instance.role != User.Role.PARTNER_USER:
                return Response(
                    {'success': False, 'message': 'Only administrators can modify internal CRM users.'},
                    status=status.HTTP_403_FORBIDDEN
                )
            if 'role' in request.data and request.data.get('role') != User.Role.PARTNER_USER:
                return Response(
                    {'success': False, 'message': 'Only administrators can change user roles.'},
                    status=status.HTTP_403_FORBIDDEN
                )
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        return response

    def destroy(self, request, *args, **kwargs):
        """
        Deactivate a user and reassign their leads safely.
        - Admins: any user (with last-admin & self-deletion guards)
        - Manager / Partner Manager: PARTNER_USER accounts only
        """
        user = request.user
        if not (user and user.is_authenticated and (
            user.role in [User.Role.ADMIN, User.Role.MANAGER, User.Role.PARTNER_MANAGER] or user.is_superuser
        )):
            return Response(
                {'success': False, 'message': 'You do not have permission to remove users from the CRM.'},
                status=status.HTTP_403_FORBIDDEN
            )

        instance = self.get_object()

        if not self._is_full_admin(user) and instance.role != User.Role.PARTNER_USER:
            return Response(
                {'success': False, 'message': 'Only administrators can remove internal CRM users.'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Prevent self-deletion
        if instance.id == request.user.id:
            return Response(
                {'success': False, 'message': 'You cannot delete your own logged-in account.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        reassign_to_id = request.data.get('reassign_to') or request.query_params.get('reassign_to')
        reassign_user = None
        if reassign_to_id:
            reassign_user = User.objects.filter(id=reassign_to_id, is_active=True).exclude(id=instance.id).first()
            if not reassign_user:
                return Response(
                    {'success': False, 'message': 'The specified reassignment user does not exist or is inactive.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        from leads.models import Lead, LeadHandover
        from accounts.models import StaffTarget

        with transaction.atomic():
            # Prevent deleting/deactivating the only remaining active administrator (serialized)
            if instance.role == 'ADMIN' and instance.is_active:
                active_admins = list(User.objects.select_for_update().filter(role='ADMIN', is_active=True))
                if len(active_admins) <= 1 and any(a.id == instance.id for a in active_admins):
                    return Response(
                        {'success': False, 'message': 'Cannot delete or deactivate the only remaining active administrator in the CRM.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            user_email = instance.email
            user_name = instance.get_full_name() or user_email

            leads_qs = Lead.objects.filter(assigned_to=instance)
            leads_count = leads_qs.count()
            if reassign_user:
                leads_qs.update(assigned_to=reassign_user)
            else:
                leads_qs.update(assigned_to=None)

            LeadHandover.objects.filter(new_assignee=instance).delete()
            StaffTarget.objects.filter(user=instance).delete()

            # Soft deactivation: preserves chat history, leads history, call recordings, audit logs
            instance.is_active = False
            instance.set_unusable_password()
            instance.save(update_fields=['is_active', 'password'])

            try:
                pu = instance.partner_profile
                if pu and pu.is_active:
                    pu.is_active = False
                    pu.save(update_fields=['is_active', 'updated_at'])
            except Exception:
                pass

            # Revoke all outstanding refresh tokens
            revoke_user_refresh_tokens(instance)

        logger.info(f"User '{user_name}' ({user_email}) deactivated by admin {request.user.email}. {leads_count} leads reallocated.")

        return Response({
            'success': True,
            'message': f"User '{user_name}' ({user_email}) has been deactivated and removed from active access.",
            'reassigned_leads_count': leads_count if reassign_user else 0,
            'unassigned_leads_count': leads_count if not reassign_user else 0
        }, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    """Allows an authenticated user to change their current password."""
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=ChangePasswordSerializer, responses={200: dict})
    def post(self, request, *args, **kwargs):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        if not user.check_password(serializer.validated_data['old_password']):
            return Response({
                'success': False,
                'message': 'Current password is incorrect.',
                'errors': {'old_password': ['Current password is incorrect.']}
            }, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user.set_password(serializer.validated_data['new_password'])
            user.save()
            revoke_user_refresh_tokens(user)

        response = Response({
            'success': True,
            'message': 'Password changed successfully.'
        }, status=status.HTTP_200_OK)
        delete_refresh_cookie(response)
        return response


RESET_CODE_LIFETIME = timedelta(minutes=15)
RESET_CODE_RESEND_DELAY = timedelta(minutes=1)
RESET_CODE_MAX_ATTEMPTS = 5


def reset_code_digest(user, code):
    return salted_hmac(
        'accounts.password-reset', f'{user.pk}:{user.reset_otp_expires_at.isoformat()}:{code}',
        algorithm='sha256',
    ).hexdigest()


class ForgotPasswordView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetRateThrottle]

    @extend_schema(request=ForgotPasswordSerializer, responses={200: dict})
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        issued_code = None
        user = None

        with transaction.atomic():
            user = User.objects.select_for_update().filter(
                email__iexact=email, is_active=True,
            ).first()
            now = timezone.now()
            if user and user.has_usable_password() and (
                not user.reset_otp_expires_at
                or user.reset_otp_expires_at <= now + RESET_CODE_LIFETIME - RESET_CODE_RESEND_DELAY
            ):
                issued_code = str(100000 + secrets.randbelow(900000))
                user.reset_otp_expires_at = now + RESET_CODE_LIFETIME
                user.reset_otp = reset_code_digest(user, issued_code)
                user.reset_otp_attempts = 0
                user.save(update_fields=['reset_otp', 'reset_otp_expires_at', 'reset_otp_attempts'])

        if issued_code and user:
            dispatch_async_mail(
                'CRM Lite - Your Password Reset Code',
                f'Your verification code is {issued_code}. It expires in 15 minutes. '
                'If you did not request a reset, you can ignore this email.',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
            )
        else:
            # Constant-time dummy HMAC calculation to defeat response timing discrepancy
            salted_hmac(
                'accounts.password-reset',
                f'dummy:{email}',
                algorithm='sha256'
            ).hexdigest()

        return Response({
            'success': True,
            'message': 'If the account is eligible, a verification code will be sent to its email address.',
        })


class ResetPasswordView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(request=ResetPasswordSerializer, responses={200: dict})
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        code = data.get('code')
        invalid = {'success': False, 'message': 'The reset request is invalid or expired.'}

        with transaction.atomic():
            users = User.objects.select_for_update().filter(is_active=True)
            if code and data.get('email'):
                user = users.filter(email__iexact=data['email']).first()
                if (
                    not user or not user.reset_otp or not user.reset_otp_expires_at
                    or user.reset_otp_expires_at <= timezone.now()
                    or user.reset_otp_attempts >= RESET_CODE_MAX_ATTEMPTS
                ):
                    return Response(invalid, status=status.HTTP_400_BAD_REQUEST)
                if not constant_time_compare(user.reset_otp, reset_code_digest(user, code)):
                    user.reset_otp_attempts += 1
                    user.save(update_fields=['reset_otp_attempts'])
                    return Response(invalid, status=status.HTTP_400_BAD_REQUEST)
            else:
                try:
                    user = users.get(pk=force_str(urlsafe_base64_decode(data['uid'])))
                except (TypeError, ValueError, OverflowError, User.DoesNotExist):
                    return Response(invalid, status=status.HTTP_400_BAD_REQUEST)
                if not default_token_generator.check_token(user, data['token']):
                    return Response(invalid, status=status.HTTP_400_BAD_REQUEST)

            user.set_password(data['new_password'])
            user.reset_otp = None
            user.reset_otp_expires_at = None
            user.reset_otp_attempts = 0
            user.save(update_fields=['password', 'reset_otp', 'reset_otp_expires_at', 'reset_otp_attempts'])
            revoke_user_refresh_tokens(user)

        response = Response({'success': True, 'message': 'Your password has been reset successfully.'})
        delete_refresh_cookie(response)
        return response

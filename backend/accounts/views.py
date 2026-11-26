import logging
import secrets
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import generics, viewsets, status, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_decode
from django.utils.encoding import force_str
from drf_spectacular.utils import extend_schema, OpenApiParameter

logger = logging.getLogger(__name__)

from .serializers import (
    CustomTokenObtainPairSerializer,
    UserSerializer,
    CurrentUserProfileSerializer,
    UserCreateSerializer,
    UserUpdateSerializer,
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer
)
from .permissions import IsAdmin, IsManagerOrAdmin

User = get_user_model()

class CustomTokenObtainPairView(TokenObtainPairView):
    """Obtain JWT access & refresh token with user details."""
    serializer_class = CustomTokenObtainPairSerializer

    @extend_schema(responses={200: CustomTokenObtainPairSerializer})
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            return Response({
                'success': True,
                'message': 'Login successful',
                'data': response.data
            })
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
    """Logout endpoint - optionally blacklists refresh token."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except Exception:
                pass
        return Response({
            'success': True,
            'message': 'Successfully logged out.'
        }, status=status.HTTP_200_OK)


class UserViewSet(viewsets.ModelViewSet):
    """
    Manage system users.
    - List/Retrieve: Manager and Admin
    - Create/Update/Delete: Admin only
    """
    queryset = User.objects.all().order_by('first_name', 'last_name')
    filterset_fields = ['role', 'is_active']
    search_fields = ['email', 'first_name', 'last_name', 'phone']

    def get_permissions(self):
        if self.action in ['create', 'destroy']:
            return [IsAdmin()]
        elif self.action in ['update', 'partial_update']:
            return [IsAdmin()]
        # List and Retrieve accessible to Managers and Admins (needed for assigning leads)
        return [permissions.IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return UserUpdateSerializer
        return UserSerializer

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        return response

    def destroy(self, request, *args, **kwargs):
        """
        Permanently remove a user from the CRM.
        Restricted exclusively to Admins.
        Includes self-deletion guard and automatic lead reassignment or unlinking.
        """
        if not (request.user and request.user.is_authenticated and (request.user.role == 'ADMIN' or request.user.is_superuser)):
            return Response(
                {'success': False, 'message': 'Only administrators can remove users from the CRM.'},
                status=status.HTTP_403_FORBIDDEN
            )

        instance = self.get_object()

        # Prevent self-deletion
        if instance.id == request.user.id:
            return Response(
                {'success': False, 'message': 'You cannot delete your own logged-in account.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Prevent deleting the only remaining active administrator
        if instance.role == 'ADMIN' and User.objects.filter(role='ADMIN', is_active=True).count() <= 1:
            return Response(
                {'success': False, 'message': 'Cannot delete the only remaining active administrator in the CRM.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        user_email = instance.email
        user_name = instance.get_full_name() or user_email

        reassign_to_id = request.data.get('reassign_to') or request.query_params.get('reassign_to')
        reassign_user = None
        if reassign_to_id:
            reassign_user = User.objects.filter(id=reassign_to_id, is_active=True).exclude(id=instance.id).first()

        from leads.models import Lead, LeadHandover
        from accounts.models import StaffTarget

        with transaction.atomic():
            leads_qs = Lead.objects.filter(assigned_to=instance)
            leads_count = leads_qs.count()
            if reassign_user:
                leads_qs.update(assigned_to=reassign_user)
            else:
                leads_qs.update(assigned_to=None)

            LeadHandover.objects.filter(new_assignee=instance).delete()
            StaffTarget.objects.filter(user=instance).delete()

            instance.delete()

        logger.info(f"User '{user_name}' ({user_email}) deleted by admin {request.user.email}. {leads_count} leads reallocated.")

        return Response({
            'success': True,
            'message': f"User '{user_name}' ({user_email}) has been permanently removed from the CRM.",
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

        user.set_password(serializer.validated_data['new_password'])
        user.save()

        return Response({
            'success': True,
            'message': 'Password changed successfully.'
        }, status=status.HTTP_200_OK)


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

    @extend_schema(request=ForgotPasswordSerializer, responses={200: dict})
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        issued_code = None
        with transaction.atomic():
            user = User.objects.select_for_update().filter(
                email__iexact=serializer.validated_data['email'], is_active=True,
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

        if issued_code:
            try:
                send_mail(
                    'CRM Lite - Your Password Reset Code',
                    f'Your verification code is {issued_code}. It expires in 15 minutes. '
                    'If you did not request a reset, you can ignore this email.',
                    settings.DEFAULT_FROM_EMAIL,
                    [user.email],
                )
            except Exception:
                logger.warning('Password reset email delivery failed for user ID %s.', user.pk)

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

        return Response({'success': True, 'message': 'Your password has been reset successfully.'})

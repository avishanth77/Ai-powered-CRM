from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Q

User = get_user_model()


def _get_partner_context(user):
    """Safely extract linked Partner details for a User from PartnerUser."""
    pu = None
    try:
        pu = user.partner_profile
    except Exception:
        pu = None
    if pu and getattr(pu, 'partner_id', None):
        return {
            'partner_id': pu.partner_id,
            'partner_name': pu.partner.name,
            'partner_code': pu.partner.code,
            'partner_role': pu.role,
        }
    return {
        'partner_id': None,
        'partner_name': None,
        'partner_code': None,
        'partner_role': None,
    }


def _sync_partner_user_link(user, partner_id=None, partner_role=None):
    """Create or update a PartnerUser record when managing PARTNER_USER accounts."""
    if user.role != User.Role.PARTNER_USER:
        return
    if not partner_id:
        return
    from partners.models import Partner, PartnerUser
    partner = Partner.objects.filter(pk=partner_id).first()
    if not partner:
        raise serializers.ValidationError({'partner': 'Selected partner does not exist.'})
    role_val = partner_role or PartnerUser.Role.PARTNER_REP
    if role_val not in dict(PartnerUser.Role.choices):
        role_val = PartnerUser.Role.PARTNER_REP
    PartnerUser.objects.update_or_create(
        user=user,
        defaults={
            'partner': partner,
            'role': role_val,
            'is_active': user.is_active,
        }
    )

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Custom JWT serializer to include user details in token payload and response."""
    username_field = User.EMAIL_FIELD

    def to_internal_value(self, data):
        data = data.copy() if hasattr(data, 'copy') else dict(data)
        identifier = str(data.get('email') or data.get('username') or '').strip()
        if identifier:
            matched_user = User.objects.filter(
                Q(email__iexact=identifier) |
                Q(username__iexact=identifier) |
                Q(email__iexact=f"{identifier}@crmlite.com")
            ).first()
            if matched_user:
                data['email'] = matched_user.email
            elif 'email' not in data and 'username' in data:
                data['email'] = identifier
        return super().to_internal_value(data)

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['email'] = user.email
        token['role'] = user.role
        token['name'] = user.get_full_name() or user.email
        return token

    def validate(self, attrs):
        identifier = str(attrs.get('email') or attrs.get('username') or '').strip()
        if identifier and '@' not in identifier:
            matched_user = User.objects.filter(
                Q(email__iexact=identifier) |
                Q(username__iexact=identifier) |
                Q(email__iexact=f"{identifier}@crmlite.com")
            ).first()
            if matched_user:
                attrs['email'] = matched_user.email
        data = super().validate(attrs)
        partner_ctx = _get_partner_context(self.user)
        data['user'] = {
            'id': self.user.id,
            'email': self.user.email,
            'first_name': self.user.first_name,
            'last_name': self.user.last_name,
            'role': self.user.role,
            'phone': self.user.phone,
            **partner_ctx,
        }
        return data


class StaffDirectorySerializer(serializers.ModelSerializer):
    """Minimal staff representation for peer collaboration / lead assignment."""
    full_name = serializers.CharField(source='get_full_name', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'first_name', 'last_name', 'full_name', 'role']
        read_only_fields = ['id', 'first_name', 'last_name', 'full_name', 'role']


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    assigned_leads_count = serializers.SerializerMethodField(read_only=True)
    partner_id = serializers.SerializerMethodField(read_only=True)
    partner_name = serializers.SerializerMethodField(read_only=True)
    partner_code = serializers.SerializerMethodField(read_only=True)
    partner_role = serializers.SerializerMethodField(read_only=True)

    def get_assigned_leads_count(self, obj):
        return obj.assigned_leads.count() if hasattr(obj, 'assigned_leads') else 0

    def get_partner_id(self, obj):
        return _get_partner_context(obj)['partner_id']

    def get_partner_name(self, obj):
        return _get_partner_context(obj)['partner_name']

    def get_partner_code(self, obj):
        return _get_partner_context(obj)['partner_code']

    def get_partner_role(self, obj):
        return _get_partner_context(obj)['partner_role']

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'phone', 'role', 'is_active', 'created_at', 'updated_at',
            'assigned_leads_count',
            'partner_id', 'partner_name', 'partner_code', 'partner_role',
        ]
        read_only_fields = [
            'id', 'email', 'role', 'is_active', 'created_at', 'updated_at',
            'assigned_leads_count', 'partner_id', 'partner_name', 'partner_code', 'partner_role',
        ]


class CurrentUserProfileSerializer(serializers.ModelSerializer):
    """
    Self-profile update serializer. Explicitly prevents privilege escalation
    and role/status manipulation (CWE-269 / CWE-915).
    """
    full_name = serializers.CharField(source='get_full_name', read_only=True)
    partner_id = serializers.SerializerMethodField(read_only=True)
    partner_name = serializers.SerializerMethodField(read_only=True)
    partner_code = serializers.SerializerMethodField(read_only=True)
    partner_role = serializers.SerializerMethodField(read_only=True)

    def get_partner_id(self, obj):
        return _get_partner_context(obj)['partner_id']

    def get_partner_name(self, obj):
        return _get_partner_context(obj)['partner_name']

    def get_partner_code(self, obj):
        return _get_partner_context(obj)['partner_code']

    def get_partner_role(self, obj):
        return _get_partner_context(obj)['partner_role']

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'phone', 'role', 'is_active', 'created_at', 'updated_at',
            'partner_id', 'partner_name', 'partner_code', 'partner_role',
        ]
        read_only_fields = [
            'id', 'email', 'role', 'is_active', 'created_at', 'updated_at',
            'partner_id', 'partner_name', 'partner_code', 'partner_role',
        ]


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True, validators=[validate_password])
    partner_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    partner = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    partner_role = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name',
            'phone', 'role', 'password',
            'partner_id', 'partner', 'partner_role',
        ]

    def validate(self, attrs):
        request = self.context.get('request')
        actor = getattr(request, 'user', None)
        target_role = attrs.get('role', User.Role.EXECUTIVE)
        if actor and actor.is_authenticated and not (actor.role == User.Role.ADMIN or actor.is_superuser):
            if actor.role in (User.Role.MANAGER, User.Role.PARTNER_MANAGER):
                if target_role != User.Role.PARTNER_USER:
                    raise serializers.ValidationError({
                        'role': 'Only administrators can create internal CRM users. You can only create Partner Users.'
                    })
            else:
                raise serializers.ValidationError({'role': 'You do not have permission to create users.'})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        partner_id = validated_data.pop('partner_id', None) or validated_data.pop('partner', None)
        partner_role = validated_data.pop('partner_role', None)
        with transaction.atomic():
            user = User.objects.create_user(password=password, **validated_data)
            if user.role == User.Role.PARTNER_USER and partner_id:
                _sync_partner_user_link(user, partner_id=partner_id, partner_role=partner_role)
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    partner_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    partner = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    partner_role = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'phone', 'role', 'is_active',
            'partner_id', 'partner', 'partner_role',
        ]

    def validate(self, attrs):
        user = self.instance
        request = self.context.get('request')
        actor = getattr(request, 'user', None)
        if actor and actor.is_authenticated and not (actor.role == User.Role.ADMIN or actor.is_superuser):
            if actor.role in (User.Role.MANAGER, User.Role.PARTNER_MANAGER):
                if user and user.role != User.Role.PARTNER_USER:
                    raise serializers.ValidationError({
                        'role': 'Only administrators can modify internal CRM users.'
                    })
                target_role = attrs.get('role', user.role if user else User.Role.PARTNER_USER)
                if target_role != User.Role.PARTNER_USER:
                    raise serializers.ValidationError({
                        'role': 'Cannot escalate a Partner User to an internal CRM role.'
                    })
            else:
                raise serializers.ValidationError({'role': 'You do not have permission to update users.'})

        if user and user.role == 'ADMIN' and user.is_active:
            target_role = attrs.get('role', user.role)
            target_is_active = attrs.get('is_active', user.is_active)
            if target_role != 'ADMIN' or not target_is_active:
                with transaction.atomic():
                    active_admins = list(
                        User.objects.select_for_update().filter(role='ADMIN', is_active=True)
                    )
                    if len(active_admins) <= 1 and any(a.id == user.id for a in active_admins):
                        raise serializers.ValidationError({
                            'role': 'Cannot demote or deactivate the only remaining active administrator in the CRM.'
                        })
        return attrs

    def update(self, instance, validated_data):
        partner_id = validated_data.pop('partner_id', None)
        if partner_id is None:
            partner_id = validated_data.pop('partner', None)
        else:
            validated_data.pop('partner', None)
        partner_role = validated_data.pop('partner_role', None)

        with transaction.atomic():
            user = super().update(instance, validated_data)
            if user.role == User.Role.PARTNER_USER:
                if partner_id:
                    _sync_partner_user_link(user, partner_id=partner_id, partner_role=partner_role)
                else:
                    try:
                        pu = user.partner_profile
                    except Exception:
                        pu = None
                    if pu:
                        changed = False
                        if partner_role and pu.role != partner_role:
                            pu.role = partner_role
                            changed = True
                        if pu.is_active != user.is_active:
                            pu.is_active = user.is_active
                            changed = True
                        if changed:
                            pu.save()
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True, write_only=True)
    new_password = serializers.CharField(required=True, write_only=True, validators=[validate_password])
    confirm_new_password = serializers.CharField(required=True, write_only=True)

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_new_password']:
            raise serializers.ValidationError({'confirm_new_password': "Passwords do not match."})
        return attrs


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)


class ResetPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    code = serializers.RegexField(r'\A[0-9]{6}\Z', required=False)
    uid = serializers.CharField(required=False, allow_blank=True)
    token = serializers.CharField(required=False, allow_blank=True)
    new_password = serializers.CharField(required=True, write_only=True, validators=[validate_password])
    confirm_new_password = serializers.CharField(required=True, write_only=True)

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_new_password']:
            raise serializers.ValidationError({'confirm_new_password': "Passwords do not match."})

        has_code = bool(attrs.get('code') and attrs.get('email'))
        has_token = bool(attrs.get('uid') and attrs.get('token'))
        if not has_code and not has_token:
            raise serializers.ValidationError({'code': "Verification code and account email are required."})

        return attrs


class StaffTargetSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_role = serializers.CharField(source='user.role', read_only=True)
    set_by_name = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()

    class Meta:
        from .models import StaffTarget
        model = StaffTarget
        fields = [
            'id',
            'user',
            'user_name',
            'user_email',
            'user_role',
            'period_month',
            'daily_calls_target',
            'daily_leads_target',
            'daily_revenue_target',
            'monthly_calls_target',
            'monthly_leads_target',
            'monthly_deals_won_target',
            'monthly_revenue_target',
            'notes',
            'is_active',
            'set_by',
            'set_by_name',
            'progress',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'set_by']

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.email

    def get_set_by_name(self, obj):
        if obj.set_by:
            return obj.set_by.get_full_name() or obj.set_by.email
        return None

    def get_progress(self, obj):
        from .services.target_service import calculate_staff_progress
        return calculate_staff_progress(obj.user, target=obj)


class StaffTargetSaveSerializer(serializers.ModelSerializer):
    """Serializer for Admin/Manager creating or customizing staff targets."""
    class Meta:
        from .models import StaffTarget
        model = StaffTarget
        fields = [
            'user',
            'period_month',
            'daily_calls_target',
            'daily_leads_target',
            'daily_revenue_target',
            'monthly_calls_target',
            'monthly_leads_target',
            'monthly_deals_won_target',
            'monthly_revenue_target',
            'notes',
            'is_active',
        ]
        extra_kwargs = {
            'period_month': {'required': False},
        }

    def validate_period_month(self, value):
        import re
        if value and not re.match(r'^\d{4}-\d{2}$', value):
            raise serializers.ValidationError("Month must be in YYYY-MM format (e.g. 2026-11).")
        return value

    def create(self, validated_data):
        from .models import StaffTarget
        from .services.target_service import get_current_period_month

        user = validated_data['user']
        period_month = validated_data.get('period_month') or get_current_period_month()
        validated_data['period_month'] = period_month

        # Auto-upsert for (user, period_month)
        target, _ = StaffTarget.objects.update_or_create(
            user=user,
            period_month=period_month,
            defaults=validated_data
        )
        return target


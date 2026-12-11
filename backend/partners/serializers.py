from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Sum
from rest_framework import serializers

from .models import (
    DealRegistration,
    Partner,
    PartnerCertification,
    PartnerCommission,
    PartnerProduct,
    PartnerUser,
)

User = get_user_model()


class PartnerSerializer(serializers.ModelSerializer):
    owner_name = serializers.SerializerMethodField(read_only=True)
    created_by_name = serializers.SerializerMethodField(read_only=True)
    partner_type_display = serializers.CharField(source='get_partner_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    users_count = serializers.IntegerField(read_only=True, default=0)
    products_count = serializers.IntegerField(read_only=True, default=0)
    leads_count = serializers.IntegerField(read_only=True, default=0)
    deal_registrations_count = serializers.IntegerField(read_only=True, default=0)
    pipeline_value = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, default=0)

    class Meta:
        model = Partner
        fields = [
            'id',
            'name',
            'code',
            'partner_type',
            'partner_type_display',
            'status',
            'status_display',
            'territory',
            'country',
            'city',
            'primary_contact_name',
            'primary_contact_email',
            'primary_contact_phone',
            'website',
            'default_commission_pct',
            'commercial_terms',
            'owner',
            'owner_name',
            'created_by',
            'created_by_name',
            'users_count',
            'products_count',
            'leads_count',
            'deal_registrations_count',
            'pipeline_value',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
        extra_kwargs = {
            'code': {'required': False, 'allow_blank': True},
        }

    def get_owner_name(self, obj):
        if not obj.owner:
            return None
        return obj.owner.get_full_name() or obj.owner.email

    def get_created_by_name(self, obj):
        if not obj.created_by:
            return None
        return obj.created_by.get_full_name() or obj.created_by.email


class PartnerUserSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source='partner.name', read_only=True)
    partner_code = serializers.CharField(source='partner.code', read_only=True)
    user_email = serializers.EmailField(source='user.email', read_only=True)
    user_first_name = serializers.CharField(source='user.first_name', read_only=True)
    user_last_name = serializers.CharField(source='user.last_name', read_only=True)
    user_full_name = serializers.SerializerMethodField(read_only=True)
    user_phone = serializers.CharField(source='user.phone', read_only=True)
    user_role = serializers.CharField(source='user.role', read_only=True)
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    # Optional inline user creation fields
    email = serializers.EmailField(write_only=True, required=False)
    password = serializers.CharField(write_only=True, required=False)
    first_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    last_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    phone = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = PartnerUser
        fields = [
            'id',
            'partner',
            'partner_name',
            'partner_code',
            'user',
            'user_email',
            'user_first_name',
            'user_last_name',
            'user_full_name',
            'user_phone',
            'user_role',
            'role',
            'role_display',
            'is_active',
            'email',
            'password',
            'first_name',
            'last_name',
            'phone',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
        extra_kwargs = {
            'user': {'required': False},
            'partner': {'required': False},
        }

    def get_user_full_name(self, obj):
        return obj.user.get_full_name() or obj.user.email

    def validate(self, attrs):
        if not self.instance:
            user_obj = attrs.get('user')
            email = (attrs.get('email') or '').strip()
            if not user_obj and not email:
                raise serializers.ValidationError({
                    'user': 'Provide an existing user ID or email/password to create a Partner User.'
                })
            if user_obj:
                if user_obj.role in ('ADMIN', 'MANAGER', 'PARTNER_MANAGER') or user_obj.is_superuser:
                    raise serializers.ValidationError({
                        'user': 'Internal admin/manager accounts cannot be linked as external Partner Users.'
                    })
                if hasattr(user_obj, 'partner_profile') and user_obj.partner_profile:
                    raise serializers.ValidationError({
                        'user': 'This user is already linked to a Partner.'
                    })
            else:
                if User.objects.filter(email__iexact=email).exists():
                    raise serializers.ValidationError({'email': 'A user with this email already exists.'})
                password = attrs.get('password')
                if not password:
                    raise serializers.ValidationError({'password': 'Password is required when creating a new user.'})
                validate_password(password)
        return attrs

    def create(self, validated_data):
        email = validated_data.pop('email', None)
        password = validated_data.pop('password', None)
        first_name = validated_data.pop('first_name', '')
        last_name = validated_data.pop('last_name', '')
        phone = validated_data.pop('phone', '')

        with transaction.atomic():
            user_obj = validated_data.get('user')
            if not user_obj:
                user_obj = User.objects.create_user(
                    email=email,
                    password=password,
                    first_name=first_name,
                    last_name=last_name,
                    phone=phone or None,
                    role=User.Role.PARTNER_USER,
                    is_active=validated_data.get('is_active', True),
                )
                validated_data['user'] = user_obj
            elif user_obj.role != User.Role.PARTNER_USER:
                user_obj.role = User.Role.PARTNER_USER
                user_obj.save(update_fields=['role'])
            return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop('email', None)
        validated_data.pop('password', None)
        first_name = validated_data.pop('first_name', None)
        last_name = validated_data.pop('last_name', None)
        phone = validated_data.pop('phone', None)

        with transaction.atomic():
            pu = super().update(instance, validated_data)
            user_fields = []
            if first_name is not None:
                pu.user.first_name = first_name
                user_fields.append('first_name')
            if last_name is not None:
                pu.user.last_name = last_name
                user_fields.append('last_name')
            if phone is not None:
                pu.user.phone = phone or None
                user_fields.append('phone')
            if 'is_active' in validated_data and pu.user.is_active != pu.is_active:
                pu.user.is_active = pu.is_active
                user_fields.append('is_active')
            if user_fields:
                pu.user.save(update_fields=user_fields)
            return pu


class PartnerProductSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source='partner.name', read_only=True)
    partner_code = serializers.CharField(source='partner.code', read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_code = serializers.CharField(source='product.code', read_only=True)
    product_unit_price = serializers.DecimalField(source='product.unit_price', max_digits=12, decimal_places=2, read_only=True)
    product_currency = serializers.CharField(source='product.currency', read_only=True)
    authorised_by_name = serializers.SerializerMethodField(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    effective_commission_pct = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = PartnerProduct
        fields = [
            'id',
            'partner',
            'partner_name',
            'partner_code',
            'product',
            'product_name',
            'product_code',
            'product_unit_price',
            'product_currency',
            'status',
            'status_display',
            'territory',
            'commission_pct',
            'effective_commission_pct',
            'valid_from',
            'valid_to',
            'authorised_by',
            'authorised_by_name',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'authorised_by', 'created_at', 'updated_at']

    def get_authorised_by_name(self, obj):
        if not obj.authorised_by:
            return None
        return obj.authorised_by.get_full_name() or obj.authorised_by.email

    def get_effective_commission_pct(self, obj):
        if obj.commission_pct is not None:
            return obj.commission_pct
        return obj.partner.default_commission_pct if obj.partner else None


class DealRegistrationSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source='partner.name', read_only=True)
    partner_code = serializers.CharField(source='partner.code', read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_code = serializers.CharField(source='product.code', read_only=True)
    submitted_by_name = serializers.SerializerMethodField(read_only=True)
    reviewed_by_name = serializers.SerializerMethodField(read_only=True)
    lead_name = serializers.CharField(source='lead.name', read_only=True, default=None)
    lead_stage = serializers.CharField(source='lead.stage.name', read_only=True, default=None)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = DealRegistration
        fields = [
            'id',
            'registration_code',
            'partner',
            'partner_name',
            'partner_code',
            'submitted_by',
            'submitted_by_name',
            'product',
            'product_name',
            'product_code',
            'customer_name',
            'customer_company',
            'customer_email',
            'customer_phone',
            'territory',
            'expected_value',
            'expected_close_date',
            'evidence',
            'status',
            'status_display',
            'has_conflict',
            'conflict_details',
            'protection_expires_at',
            'lead',
            'lead_name',
            'lead_stage',
            'reviewed_by',
            'reviewed_by_name',
            'reviewed_at',
            'review_notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'registration_code',
            'submitted_by',
            'status',
            'has_conflict',
            'conflict_details',
            'protection_expires_at',
            'lead',
            'reviewed_by',
            'reviewed_at',
            'review_notes',
            'created_at',
            'updated_at',
        ]
        extra_kwargs = {
            'partner': {'required': False},
        }

    def get_submitted_by_name(self, obj):
        if not obj.submitted_by:
            return None
        return obj.submitted_by.get_full_name() or obj.submitted_by.email

    def get_reviewed_by_name(self, obj):
        if not obj.reviewed_by:
            return None
        return obj.reviewed_by.get_full_name() or obj.reviewed_by.email

    def validate(self, attrs):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not self.instance and user and not user.is_superuser and user.role == 'PARTNER_USER':
            pu = getattr(user, 'partner_profile', None)
            if not pu or not pu.is_active:
                raise serializers.ValidationError({'partner': 'Active PartnerUser mapping required.'})
            attrs['partner'] = pu.partner
        elif not self.instance and not attrs.get('partner'):
            raise serializers.ValidationError({'partner': 'Partner is required.'})

        email = (attrs.get('customer_email', getattr(self.instance, 'customer_email', '')) or '').strip()
        phone = (attrs.get('customer_phone', getattr(self.instance, 'customer_phone', '')) or '').strip()
        company = (attrs.get('customer_company', getattr(self.instance, 'customer_company', '')) or '').strip()
        if not email and not phone and not company:
            raise serializers.ValidationError({
                'customer_email': 'Provide at least customer email, phone, or company name.'
            })
        return attrs


class DealRegistrationReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=['ACCEPT', 'REJECT', 'ACCEPTED', 'REJECTED'])
    protection_days = serializers.IntegerField(required=False, default=90, min_value=1, max_value=365)
    review_notes = serializers.CharField(required=False, allow_blank=True, default='')
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )


class PartnerCommissionSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source='partner.name', read_only=True)
    partner_code = serializers.CharField(source='partner.code', read_only=True)
    lead_name = serializers.CharField(source='lead.name', read_only=True)
    lead_company = serializers.CharField(source='lead.company_name', read_only=True)
    product_name = serializers.CharField(source='product.name', read_only=True, default=None)
    product_code = serializers.CharField(source='product.code', read_only=True, default=None)
    approved_by_name = serializers.SerializerMethodField(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = PartnerCommission
        fields = [
            'id',
            'partner',
            'partner_name',
            'partner_code',
            'lead',
            'lead_name',
            'lead_company',
            'product',
            'product_name',
            'product_code',
            'deal_value',
            'commission_pct',
            'commission_amount',
            'status',
            'status_display',
            'approved_by',
            'approved_by_name',
            'approved_at',
            'paid_at',
            'notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'approved_by', 'approved_at', 'paid_at', 'created_at', 'updated_at']

    def get_approved_by_name(self, obj):
        if not obj.approved_by:
            return None
        return obj.approved_by.get_full_name() or obj.approved_by.email


class PartnerCertificationSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source='partner.name', read_only=True)
    partner_code = serializers.CharField(source='partner.code', read_only=True)
    user_name = serializers.SerializerMethodField(read_only=True)
    user_email = serializers.EmailField(source='user.email', read_only=True, default=None)
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_code = serializers.CharField(source='product.code', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = PartnerCertification
        fields = [
            'id',
            'partner',
            'partner_name',
            'partner_code',
            'user',
            'user_name',
            'user_email',
            'product',
            'product_name',
            'product_code',
            'title',
            'status',
            'status_display',
            'certified_at',
            'expires_at',
            'notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_user_name(self, obj):
        if not obj.user:
            return None
        return obj.user.get_full_name() or obj.user.email


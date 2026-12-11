from django.contrib import admin
from .models import (
    Partner,
    PartnerUser,
    PartnerProduct,
    DealRegistration,
    PartnerCommission,
    PartnerCertification,
)


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'partner_type', 'status', 'territory', 'default_commission_pct', 'created_at']
    search_fields = ['name', 'code', 'territory', 'primary_contact_email']
    list_filter = ['partner_type', 'status']


@admin.register(PartnerUser)
class PartnerUserAdmin(admin.ModelAdmin):
    list_display = ['user', 'partner', 'role', 'is_active', 'created_at']
    list_filter = ['role', 'is_active']


@admin.register(PartnerProduct)
class PartnerProductAdmin(admin.ModelAdmin):
    list_display = ['partner', 'product', 'status', 'territory', 'commission_pct', 'valid_from', 'valid_to']
    list_filter = ['status']


@admin.register(DealRegistration)
class DealRegistrationAdmin(admin.ModelAdmin):
    list_display = ['registration_code', 'partner', 'product', 'customer_name', 'expected_value', 'status', 'has_conflict', 'created_at']
    list_filter = ['status', 'has_conflict']
    search_fields = ['registration_code', 'customer_name', 'customer_company', 'customer_email']


@admin.register(PartnerCommission)
class PartnerCommissionAdmin(admin.ModelAdmin):
    list_display = ['partner', 'lead', 'product', 'deal_value', 'commission_pct', 'commission_amount', 'status', 'created_at']
    list_filter = ['status']


@admin.register(PartnerCertification)
class PartnerCertificationAdmin(admin.ModelAdmin):
    list_display = ['partner', 'user', 'product', 'title', 'status', 'certified_at', 'expires_at']
    list_filter = ['status']


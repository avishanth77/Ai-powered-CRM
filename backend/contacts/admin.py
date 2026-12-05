from django.contrib import admin
from .models import Contact


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'email', 'company_name', 'lead', 'assigned_to', 'created_at')
    list_filter = ('converted_at', 'created_at')
    search_fields = ('name', 'phone', 'email', 'company_name', 'lead_info')
    readonly_fields = ('converted_at', 'created_at', 'updated_at')
    ordering = ('-created_at',)

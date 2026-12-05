from django.conf import settings
from django.db import models


class Contact(models.Model):
    """
    Pre-lead contact record storing prospect details and lead context
    before the contact is converted into an active CRM Lead.
    """
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=25, blank=True, default='', db_index=True)
    email = models.EmailField(blank=True, null=True, db_index=True)
    company_name = models.CharField(max_length=150, blank=True, default='')
    lead_info = models.TextField(
        blank=True,
        default='',
        help_text='Lead information, inquiry notes, or context before conversion to a Lead'
    )
    source = models.ForeignKey(
        'leads.LeadSource',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contacts'
    )
    lead = models.OneToOneField(
        'leads.Lead',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='source_contact'
    )
    converted_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_contacts'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_contacts'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['phone']),
            models.Index(fields=['email']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        status = f"Lead #{self.lead_id}" if self.lead_id else "Unconverted"
        return f"{self.name} ({status})"

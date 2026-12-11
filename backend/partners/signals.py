from django.db.models.signals import post_save
from django.dispatch import receiver

from leads.models import Lead
from leads.permissions import is_won_stage
from .services import create_partner_commission_for_won_lead


@receiver(post_save, sender=Lead)
def auto_create_partner_commission_on_won(sender, instance, **kwargs):
    """Ensure PartnerCommission is created whenever a partner-attributed Lead enters Won."""
    if instance.partner_id and is_won_stage(instance.stage):
        create_partner_commission_for_won_lead(instance)


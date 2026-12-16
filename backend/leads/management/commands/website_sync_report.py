from django.core.management.base import BaseCommand
from django.db.models import Count

from contacts.models import Contact
from leads.models import Lead, WebsiteProfile, WebsiteSyncState


class Command(BaseCommand):
    help = 'Print website sync summary counts (no personal data).'

    def handle(self, *args, **options):
        state = WebsiteSyncState.get_solo()
        class_counts = {
            row['classification']: row['total']
            for row in WebsiteProfile.objects.values('classification').annotate(total=Count('id'))
        }
        website_leads_count = Lead.objects.filter(website_profiles__isnull=False).distinct().count()
        inbox_contacts_count = Contact.objects.filter(website_profile__isnull=True, lead__isnull=True).count()
        # Contacts that have a WebsiteProfile and are unconverted:
        website_inbox_count = Contact.objects.filter(website_profile__isnull=False, lead__isnull=True).count()
        possible_duplicates_count = WebsiteProfile.objects.filter(possible_duplicate_of__isnull=False).count()

        self.stdout.write('Website Sync Report')
        self.stdout.write(f'  Sync enabled: {state.enabled}')
        self.stdout.write(f'  Last success at: {state.last_success_at or "Never"}')
        self.stdout.write(f'  Rows received (24h): {state.rows_received_24h}')
        self.stdout.write(f'  Profiles total: {sum(class_counts.values())}')
        for cls_key, _ in WebsiteProfile.Classification.choices:
            self.stdout.write(f'    - {cls_key}: {class_counts.get(cls_key, 0)}')
        self.stdout.write(f'  Leads created/linked from website: {website_leads_count}')
        self.stdout.write(f'  Website inbox contacts (unconverted): {website_inbox_count}')
        self.stdout.write(f'  Other unconverted contacts: {inbox_contacts_count}')
        self.stdout.write(f'  Possible duplicates: {possible_duplicates_count}')

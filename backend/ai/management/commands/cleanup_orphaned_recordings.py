import os
import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone
from ai.models import Call

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Purge expired and orphaned call audio recordings to enforce media retention policies."

    def add_arguments(self, parser):
        parser.add_argument(
            '--retention-days',
            type=int,
            default=90,
            help='Retention policy threshold in days (default: 90 days).'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Simulate deletion without deleting any files.'
        )

    def handle(self, *args, **options):
        retention_days = options['retention_days']
        dry_run = options['dry_run']
        cutoff_date = timezone.now() - timedelta(days=retention_days)

        self.stdout.write(f"Evaluating recordings older than {cutoff_date:%Y-%m-%d} (retention: {retention_days} days)...")

        # 1. Expire audio files from old Call records while preserving transcripts and summaries
        expired_calls = Call.objects.filter(
            started_at__lt=cutoff_date,
            audio_file__isnull=False
        ).exclude(audio_file='')

        expired_count = 0
        for call in expired_calls:
            if not dry_run:
                try:
                    if call.audio_file:
                        call.audio_file.delete(save=False)
                    call.audio_file = None
                    call.save(update_fields=['audio_file'])
                    expired_count += 1
                except Exception as e:
                    self.stderr.write(f"Error purging audio for Call #{call.id}: {e}")
            else:
                expired_count += 1

        self.stdout.write(self.style.SUCCESS(
            f"{'[DRY RUN] Would purge' if dry_run else 'Purged'} {expired_count} expired call audio file(s)."
        ))

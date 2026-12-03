from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.community_media.models import OutboxEvent, PlaybackEvent, UploadSession
from apps.community_media.storage import ObjectStore, StorageUnavailable
from apps.community_media.uploads import abort_upload
from apps.core.exceptions import Conflict


class Command(BaseCommand):
    help = "Bounded cleanup of expired uploads and seven-day telemetry/delivered outbox retention. Run hourly."

    def handle(self, *args, **options):
        now = timezone.now()
        count = 0
        store = ObjectStore()
        expired = UploadSession.objects.filter(
            expires_at__lt=now, completed_at__isnull=True, aborted_at__isnull=True
        ).select_related("creator")[:100]
        for upload in expired:
            try:
                abort_upload(upload.creator, upload.pk, store)
                count += 1
            except (Conflict, StorageUnavailable):
                continue  # Retry on the next sweep; never claim storage cleanup succeeded when it failed.
        cutoff = now - timedelta(days=7)
        for model, query in [(PlaybackEvent, {"received_at__lt": cutoff}), (OutboxEvent, {"delivered_at__lt": cutoff})]:
            ids = list(model.objects.filter(**query).values_list("pk", flat=True)[:1000])
            model.objects.filter(pk__in=ids).delete()
        self.stdout.write(f"Aborted {count} expired uploads; retention batches completed")

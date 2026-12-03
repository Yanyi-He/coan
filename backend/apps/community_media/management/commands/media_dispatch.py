import logging
import time

from django.core.management.base import BaseCommand

from apps.community_media.jobs import recover_jobs
from apps.community_media.outbox import dispatch_batch, producer

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Deliver media outbox records and recover abandoned processing leases. Safe to replicate."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--batch-size", type=int, default=100)

    def handle(self, *args, **options):
        broker = producer()
        limit = max(1, min(500, options["batch_size"]))
        while True:
            recover_jobs(limit)
            count = dispatch_batch(broker, limit)
            if options["once"]:
                self.stdout.write(f"Delivered {count} events")
                return
            time.sleep(0.2 if count else 2)

"""Re-encrypt every EncryptedTextField value with the newest key in FIELD_ENCRYPTION_KEYS.

Rotation: put the new key first in FIELD_ENCRYPTION_KEYS and keep the old one after it, deploy, run
this command, then remove the old key and deploy again. Values that no configured key can decrypt are
left untouched and counted, so a missing key is visible before anything is dropped.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.fields import EncryptedTextField, Undecryptable

BATCH = 500


class Command(BaseCommand):
    help = "Re-encrypt encrypted fields with the newest FIELD_ENCRYPTION_KEYS entry."

    def handle(self, *args: Any, **options: Any) -> None:
        for model in apps.get_models():
            fields = [f.name for f in model._meta.get_fields() if isinstance(f, EncryptedTextField)]
            if not fields:
                continue
            rotated = undecryptable = 0
            for obj in model._default_manager.only("pk", *fields).iterator(chunk_size=BATCH):
                values = {name: getattr(obj, name) for name in fields}
                if any(isinstance(v, Undecryptable) for v in values.values()):
                    undecryptable += 1
                    continue
                with transaction.atomic():
                    model._default_manager.filter(pk=obj.pk).update(**values)  # encrypts with the newest key
                rotated += 1
            label = model._meta.label
            self.stdout.write(f"{label}: {rotated} rotated, {undecryptable} not decryptable with any key")
            if undecryptable:
                self.stderr.write(f"{label}: keep the old key until the {undecryptable} rows above are resolved")

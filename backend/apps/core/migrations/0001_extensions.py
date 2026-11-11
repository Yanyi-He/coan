from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations


class Migration(migrations.Migration):
    """pg_trgm powers fuzzy forum search; it must exist before forum indexes are created."""

    initial = True
    dependencies: list[tuple[str, str]] = []
    # "__first__" resolves to forum's first migration once it exists and is ignored by
    # makemigrations before then, so this works on a fresh checkout.
    run_before = [("forum", "__first__")]
    operations = [TrigramExtension()]

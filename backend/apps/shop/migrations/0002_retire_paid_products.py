"""Take the items COAN would have to buy off the shop (2026-12).

Gift and transit cards, the museum pass and merchandise cost money to supply, and the tax clinic
slot assumed a clinic that is not confirmed. Products stay in the table because past orders refer
to them (Redemption.product is PROTECT). Open orders are refunded separately with
`manage.py retire_products`, which also notifies members.
"""

from django.db import migrations

RETIRED = ["presto-25", "grocery-50", "rom-pass", "coan-tote", "coan-toque", "tax-clinic"]


def retire(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    Product.objects.filter(slug__in=RETIRED).update(is_active=False)


class Migration(migrations.Migration):
    dependencies = [("shop", "0001_initial")]

    operations = [migrations.RunPython(retire, migrations.RunPython.noop)]

"""Create both content locales. Wagtail only creates the default one (LANGUAGE_CODE), and the CMS
API answers 404 for any query in a locale that does not exist, which the site would show as an
outage on a fresh database."""

from django.db import migrations


def create_locales(apps, schema_editor):
    Locale = apps.get_model("wagtailcore", "Locale")
    for code in ("en", "zh-hans"):
        Locale.objects.get_or_create(language_code=code)


class Migration(migrations.Migration):
    dependencies = [("cms", "0001_initial"), ("wagtailcore", "0001_initial")]
    operations = [migrations.RunPython(create_locales, migrations.RunPython.noop)]

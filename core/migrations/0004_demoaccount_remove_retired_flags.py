import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def remove_retired_flags(apps, schema_editor):
    apps.get_model("core", "FeatureToggle").objects.using(
        schema_editor.connection.alias
    ).filter(slug__in=("enable_sep", "households")).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_sitebanner_systemsetting"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DemoAccount",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.RunPython(remove_retired_flags, migrations.RunPython.noop),
    ]

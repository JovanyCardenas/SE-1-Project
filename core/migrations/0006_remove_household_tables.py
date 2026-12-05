from django.db import migrations
from django.db.migrations.recorder import MigrationRecorder


HOUSEHOLD_TABLES = (
    "households_choreassignment",
    "households_expenseshare",
    "households_housenote",
    "households_householdmember",
    "households_chore",
    "households_expense",
    "households_household",
)


def remove_households(apps, schema_editor):
    connection = schema_editor.connection
    existing_tables = set(connection.introspection.table_names())
    for table in HOUSEHOLD_TABLES:
        if table in existing_tables:
            schema_editor.execute(f"DROP TABLE {schema_editor.quote_name(table)}")

    apps.get_model("contenttypes", "ContentType").objects.using(
        connection.alias
    ).filter(app_label="households").delete()
    MigrationRecorder(connection).migration_qs.filter(app="households").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0005_demoaccount_password_token"),
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [migrations.RunPython(remove_households)]

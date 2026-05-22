from django.db import migrations, models
from datetime import timedelta


def backfill_total_duration_days(apps, schema_editor):
    UserSubscription = apps.get_model("users", "UserSubscription")

    for sub in UserSubscription.objects.all():
        if sub.start_date and sub.end_date:
            delta = sub.end_date - sub.start_date
            sub.total_duration_days = delta.days + 1
            sub.save(update_fields=["total_duration_days"])


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0048_usersubscription_total_duration_days'),
    ]

    operations = [
        migrations.RunPython(backfill_total_duration_days),
    ]


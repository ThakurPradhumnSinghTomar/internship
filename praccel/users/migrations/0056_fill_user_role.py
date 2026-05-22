from django.db import migrations


def fill_user_role(apps, schema_editor):
    User = apps.get_model("users", "User")

    for user in User.objects.all().iterator():
        if user.is_superuser:
            user.role = "admin"
        elif user.is_teacher:
            user.role = "teacher"
        else:
            user.role = "student"

        user.save(update_fields=["role"])


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0055_user_role"),
    ]

    operations = [
        migrations.RunPython(fill_user_role),
    ]


# praccel/users/migrations/0032_populate_session_devices.py

from django.db import migrations


def create_devices_from_sessions(apps, schema_editor):
    """
    Create UserDevice objects from the user_agent in existing UserSession objects.
    """
    UserSession = apps.get_model("users", "UserSession")
    UserDevice = apps.get_model("users", "UserDevice")

    for session in UserSession.objects.filter(device__isnull=True).iterator():
        # Find or create the device based on the user and user_agent
        device, created = UserDevice.objects.get_or_create(
            user=session.user,
            user_agent=session.user_agent,
            defaults={"last_known_ip": session.ip_address},
        )
        # Link the session to the new device
        session.device = device
        session.save(update_fields=["device"])


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0031_alter_usersession_last_login_time_userdevice_and_more"),
    ]

    operations = [
        migrations.RunPython(create_devices_from_sessions, migrations.RunPython.noop),
    ]

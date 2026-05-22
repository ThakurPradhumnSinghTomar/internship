# praccel/users/signals.py

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from constance.signals import config_updated
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .models import UserSession

User = get_user_model()


@receiver(config_updated)
def enforce_session_limit_on_change(sender, key, new_value, **kwargs):
    """
    This signal receiver listens for changes in the constance config.
    If MAX_LOGIN_DEVICES is updated, it immediately enforces the new limit
    across all users.
    """
    if key == "MAX_LOGIN_DEVICES":
        try:
            # Ensure the new value is an integer
            limit = int(new_value)

            # Find all users who have more sessions than the new limit
            users_over_limit = User.objects.annotate(
                session_count=Count("sessions")
            ).filter(session_count__gt=limit)

            # For each of these users, trim their oldest sessions
            for user in users_over_limit:
                # Calculate how many sessions to delete
                sessions_to_remove_count = user.session_count - limit

                # Find the IDs of the oldest sessions to be deleted
                sessions_to_delete_ids = (
                    UserSession.objects.filter(user=user)
                    .order_by("first_login_time")
                    .values_list("id", flat=True)[:sessions_to_remove_count]
                )

                # Perform a single bulk delete operation for this user
                if sessions_to_delete_ids:
                    UserSession.objects.filter(
                        id__in=list(sessions_to_delete_ids)
                    ).delete()

        except (ValueError, TypeError):
            print("error")
            # Handle cases where the new_value might not be a valid number
            pass


# NEW pre_save signal to store the old password hash
@receiver(pre_save, sender=User)
def store_old_password_hash(sender, instance, **kwargs):
    """
    Before saving, store the user's current password hash from the database
    onto the instance so we can compare it later.
    """
    if instance.pk:
        try:
            original_user = User.objects.get(pk=instance.pk)
            # Attach the old hash to a temporary attribute
            instance._original_password_hash = original_user.password
        except User.DoesNotExist:
            instance._original_password_hash = None


@receiver(post_save, sender=User)
def invalidate_sessions_on_password_change(sender, instance, created, **kwargs):
    """
    When a user is saved, check if their password has changed.
    If it has, delete all of their active sessions.
    """
    # Don't run on user creation or if the temporary attribute doesn't exist
    if not created and hasattr(instance, "_original_password_hash"):

        # Compare the old hash with the new one
        if instance.password != instance._original_password_hash:
            User.objects.filter(pk=instance.pk).update(
                password_changed_at=timezone.now()
            )
            sessions_to_delete = UserSession.objects.filter(user=instance)
            deleted_count, _ = sessions_to_delete.delete()

            if deleted_count > 0:
                print(
                    f"✅ Invalidated {deleted_count} session(s) for user {instance.username} due to password change."
                )

        # Clean up the temporary attribute
        del instance._original_password_hash


# This receiver function will run every time a setting is changed in the admin
@receiver(config_updated)
def broadcast_constance_change(sender, key, new_value, **kwargs):
    """
    Listens for changes from django-constance and broadcasts them
    to the 'site_updates' WebSocket group.
    """
    channel_layer = get_channel_layer()

    print(f"✅ Constance setting changed: {key} = {new_value}. Broadcasting update...")

    # Broadcast the specific key and its new value
    async_to_sync(channel_layer.group_send)(
        "site_updates",  # The name of our group
        {
            "type": "send_config_update",  # Calls the send_config_update method on the consumer
            "payload": {
                "key": key,
                "value": new_value,
            },
        },
    )

# notifications/tasks.py
from asgiref.sync import async_to_sync
from celery import shared_task
from channels.layers import get_channel_layer
from django.contrib.auth import get_user_model

from .models import Notification

# from firebase_admin import messaging
# import firebase_admin
# from firebase_admin import credentials

# Initialize FCM once globally (if needed)
# cred = credentials.Certificate("path/to/firebase_credentials.json")
# firebase_admin.initialize_app(cred)


@shared_task
def send_notification(user_id, title, message, notification_type="info"):
    """
    General-purpose notification task.
    Creates a Notification object and sends WebSocket (optional: FCM push).
    """
    User = get_user_model()
    user = User.objects.get(id=user_id)
    notification = Notification.objects.create(
        user=user, title=title, message=message, type=notification_type
    )

    # Send WebSocket if user is online
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f"user_{str(user_id)}",
        {
            "type": "notify",
            "content": {
                "title": title,
                "type": notification_type,
                "message": message,
                "created_at": str(notification.created_at),
            },
        },
    )

    # Optional: FCM push
    # if user.fcm_token:
    #     msg = messaging.Message(
    #         notification=messaging.Notification(title=title, body=message),
    #         token=user.fcm_token,
    #     )
    #     messaging.send(msg)


@shared_task
def send_passage_assigned_notification(user_id, teacher_name, passage_title):
    """
    Triggered when a teacher assigns a new passage.
    Creates a Notification and sends WebSocket.
    """
    title = "New Passage Assigned"
    message = f"{teacher_name} has assigned you a new passage: '{passage_title}'."
    notification_type = "info"

    # Use the generic notification task
    send_notification.delay(user_id, title, message, notification_type)

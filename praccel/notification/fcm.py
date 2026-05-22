from praccel.users.models import UserDevice
from firebase_admin import messaging


def send_push_notification(fcm_token, title, body, data=None):
    """
    Sends a push notification to a specific device using Firebase Cloud Messaging.
    """

    if not fcm_token:
        return False

    try:
        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            data=data or {},
            token=fcm_token,
        )

        response = messaging.send(message)
        return response

    except Exception as e:
        print("FCM Error:", e)
        return False


def notify_user_all_devices(user, title, body, data=None):
    devices = UserDevice.objects.filter(user=user).exclude(fcm_token__isnull=True)

    for device in devices:
        send_push_notification(
            device.fcm_token,
            title,
            body,
            data=data,
        )


def push_assignment_notification(student, content, assignment, type_):
    notify_user_all_devices(
        student.user,
        title="New Assignment",
        body=f"You have a new {type_} assignment: {content.content}",
        data={
            "assignment_id": str(assignment.id),
            "reading_content_id": str(content.id),
            "type": type_
        },
    )


def send_subscription_notification(subscription, reminder_type):
    user = subscription.user
    plan_name = subscription.subscription.name

    messages = {
            "7_days": (
                f"Your {plan_name} subscription expires in 7 days. "
                "Renew your subscription now"
            ),
            "3_days": (
                f"Your {plan_name} subscription expires in 3 days. "
                "Renew your subscription now"
            ),
            "expiry_day": (
                f"Your {plan_name} subscription expires today. "
                "Renew your subscription now"
            ),
            "post_expiry": (
                f"Your {plan_name} subscription has expired. "
                "Renew your subscription now"
            ),
        }
    notify_user_all_devices(
        user=user,
        title="Praccel Subscription Reminder",
        body=messages[reminder_type],
        data={
            "type": "SUBSCRIPTION_REMINDER",
            "reminder_type": reminder_type,
            "subscription_id": str(subscription.id),
        },
    )


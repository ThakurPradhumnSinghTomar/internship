# your_app/tasks.py

import logging
from datetime import timedelta

from celery import shared_task
from constance import config
from django.contrib.auth import get_user_model
from django.db.models import Count, Prefetch, Q
from django.utils import timezone

from praccel.core.email_service import EmailService
from praccel.notification.fcm import send_subscription_notification
from praccel.student_tracking.models import StudentActivity

from .models import UserDevice, UserSubscription

logger = logging.getLogger(__name__)

User = get_user_model()


@shared_task(name="check_for_multiple_user_ips", acts_late=True)
def check_for_multiple_user_ips(threshold=2):
    """
    Finds users who have UserDevice entries with more than `threshold` distinct IPs
    in the last 24 hours and sends a report to the admin.
    """
    print("Starting daily check for multiple user IPs...")

    yesterday = timezone.now() - timedelta(days=1)

    recent_devices_qs = UserDevice.objects.filter(last_seen__gte=yesterday)

    users_qs = (
        User.objects.prefetch_related(
            Prefetch("devices", queryset=recent_devices_qs, to_attr="recent_devices")
        )
        .annotate(
            distinct_ip_count=Count(
                "devices__last_known_ip",
                distinct=True,
                filter=Q(devices__last_seen__gte=yesterday)
                & ~Q(devices__last_known_ip=None),
            ),
            device_rows_count=Count(
                "devices",
                filter=Q(devices__last_seen__gte=yesterday),
            ),
        )
        .filter(distinct_ip_count__gte=threshold)
    )

    if not users_qs.exists():
        print(
            "No suspicious activity found. All users have single IPs (or below threshold)."
        )
        return "No suspicious activity."

    report_data = []
    for user in users_qs:
        # collect distinct IPs
        ips = list(
            UserDevice.objects.filter(user=user, last_seen__gte=yesterday)
            .values_list("last_known_ip", flat=True)
            .distinct()
        )
        # dedupe and remove falsy
        seen = set()
        distinct_ips = []
        for ip in ips:
            if ip and ip not in seen:
                seen.add(ip)
                distinct_ips.append(ip)

        # get device rows, last_seen desc
        device_rows_qs = (
            UserDevice.objects.filter(user=user, last_seen__gte=yesterday)
            .values("last_known_ip", "last_seen", "user_agent")
            .order_by("-last_seen")
        )
        device_rows = [
            {
                "ip": r["last_known_ip"],
                "last_seen": r["last_seen"],
                "user_agent": r["user_agent"],
            }
            for r in device_rows_qs
        ]

        report_data.append(
            {
                "username": user.username,
                "distinct_ip_count": len(distinct_ips),
                "distinct_ips": distinct_ips,
                "device_rows_count": len(device_rows),
                "device_rows": device_rows,
            }
        )

    # Sort by IP count desc, then device rows desc
    report_data.sort(
        key=lambda x: (x["distinct_ip_count"], x["device_rows_count"]), reverse=True
    )

    EmailService.send_admin_alert_email(report_data)
    return (
        f"Found and reported {len(report_data)} users with >= {threshold} distinct IPs."
    )


@shared_task
def delete_old_logs():
    retention_days = config.LOG_RETENTION_DAYS  # get from admin, default 30
    cutoff_date = timezone.now() - timedelta(days=retention_days)

    # Delete old UserDevice logs
    user_device_deleted, _ = UserDevice.objects.filter(
        last_seen__lt=cutoff_date
    ).delete()

    # Delete old StudentActivity logs
    student_activity_deleted, _ = StudentActivity.objects.filter(
        timestamp__lt=cutoff_date
    ).delete()

    logger.info(
        f"Deleted {user_device_deleted} UserDevice logs older than {retention_days} days"
    )
    logger.info(
        f"Deleted {student_activity_deleted} StudentActivity logs older than {retention_days} days"
    )

    return {
        "user_devices_deleted": user_device_deleted,
        "student_activities_deleted": student_activity_deleted,
    }


@shared_task
def check_and_expire_subscriptions():
    """
    This task checks all active subscriptions and expires them if needed.
    It should be scheduled to run once a day (e.g., at midnight).
    """
    now = timezone.now()

    # Select only ACTIVE subscriptions that have end_date in the past
    expired_subs = UserSubscription.objects.filter(
        status=UserSubscription.SubscriptionStatus.ACTIVE,
        end_date__isnull=False,
        end_date__lt=now,
    )

    # Count before update (optional)
    expired_count = expired_subs.count()

    # Update statuses in bulk
    expired_subs.update(
        status=UserSubscription.SubscriptionStatus.EXPIRED, updated_at=now
    )

    return f"Expired {expired_count} subscriptions at {now}"


@shared_task(name="subscription_reminder_7_days")
def subscription_reminder_7_days():
    today = timezone.localdate()

    subs = UserSubscription.objects.filter(
        status=UserSubscription.SubscriptionStatus.ACTIVE,
        end_date__isnull=False,
        reminder_7d_sent=False,
    )

    for sub in subs:
        days_left = (sub.end_date.date() - today).days

        if days_left == 7:
            send_subscription_notification(sub, "7_days")
            sub.reminder_7d_sent = True
            sub.save(update_fields=["reminder_7d_sent"])


@shared_task(name="subscription_reminder_3_days")
def subscription_reminder_3_days():
    today = timezone.localdate()

    subs = UserSubscription.objects.filter(
        status=UserSubscription.SubscriptionStatus.ACTIVE,
        end_date__isnull=False,
        reminder_3d_sent=False,
    )

    for sub in subs:
        days_left = (sub.end_date.date() - today).days

        if days_left == 3:
            send_subscription_notification(sub, "3_days")
            sub.reminder_3d_sent = True
            sub.save(update_fields=["reminder_3d_sent"])


@shared_task(name="subscription_expiry_day_reminder")
def subscription_expiry_day_reminder():
    today = timezone.localdate()

    subs = UserSubscription.objects.filter(
        status=UserSubscription.SubscriptionStatus.ACTIVE,
        end_date__isnull=False,
        reminder_expiry_sent=False,
    )

    for sub in subs:
        if sub.end_date.date() == today:
            send_subscription_notification(sub, "expiry_day")
            sub.reminder_expiry_sent = True
            sub.save(update_fields=["reminder_expiry_sent"])


@shared_task(name="subscription_post_expiry_reminder")
def subscription_post_expiry_reminder():
    today = timezone.localdate()

    subs = UserSubscription.objects.filter(
        status=UserSubscription.SubscriptionStatus.EXPIRED,
        end_date__isnull=False,
        reminder_post_expiry_sent=False,
    )

    for sub in subs:
        days_after = (today - sub.end_date.date()).days

        if days_after == 3:
            send_subscription_notification(sub, "post_expiry")
            sub.reminder_post_expiry_sent = True
            sub.save(update_fields=["reminder_post_expiry_sent"])


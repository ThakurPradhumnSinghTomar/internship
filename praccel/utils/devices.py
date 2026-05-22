from user_agents import parse
from praccel.users.models import UserDevice


def create_or_update_device(request, user):
    """
    Detects a physical device based on fingerprinting.
    Creates a new UserDevice if not seen before, else updates.
    """

    ua_string = request.META.get("HTTP_USER_AGENT", "") or ""
    ua = parse(ua_string)

    browser = ua.browser.family or "Unknown"
    browser_version = ua.browser.version_string or "Unknown"
    os = ua.os.family or "Unknown"

    if ua.is_mobile:
        device_type = "mobile"
    elif ua.is_tablet:
        device_type = "tablet"
    else:
        device_type = "desktop"

    fingerprint = f"{browser}-{os}-{device_type}"

    # Optional FCM token (frontend must send it)
    fcm_token = (
        request.data.get("fcm_token")
        if hasattr(request, "data")
        else request.headers.get("X-FCM-Token")
    )

    # IP Address
    client_ip = request.META.get("HTTP_X_FORWARDED_FOR")
    if client_ip:
        client_ip = client_ip.split(",")[0].strip()
    else:
        client_ip = request.META.get("REMOTE_ADDR", "unknown")

    # Try to reuse existing device
    device_obj, created = UserDevice.objects.get_or_create(
        user=user,
        fingerprint=fingerprint,
        defaults={
            "raw_user_agent": ua_string,
            "browser": browser,
            "browser_version": browser_version,
            "os": os,
            "device_type": device_type,
            "last_known_ip": client_ip,
            "fcm_token": fcm_token,
        },
    )

    # Update device fields every login
    device_obj.raw_user_agent = ua_string
    device_obj.last_known_ip = client_ip

    if fcm_token:
        device_obj.fcm_token = fcm_token

    device_obj.save()

    return device_obj


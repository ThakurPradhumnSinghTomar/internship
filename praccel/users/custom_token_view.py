import math
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from constance import config
from constance import settings as constance_settings
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt import exceptions
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from praccel.users.api.serializers import UserSerializer
from praccel.users.models import UserDevice, UserSession, UserSubscription
from praccel.users.permissions import IsSessionActive
from praccel.utils.devices import create_or_update_device

# Retrieve the timedelta objects from your settings
access_timedelta = settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]
refresh_timedelta = settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]

ist = ZoneInfo("Asia/Kolkata")
User = get_user_model()


def get_client_ip(request):
    """Gets the real client IP address from the request."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0].strip()
    else:
        ip = request.META.get("REMOTE_ADDR", "unknown")
    return ip


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    This is the definitive and final version that correctly handles session logic.
    """

    def validate(self, attrs):
        # Step 1: Manually authenticate the user.
        user = authenticate(
            username=attrs.get(self.username_field), password=attrs.get("password")
        )

        if not user:
            raise exceptions.AuthenticationFailed(
                "Invalid credentials, please try again."
            )

        # Step 2: Get the user's full profile.
        user_with_profile = User.objects.select_related("student", "teacher").get(
            id=user.id
        )

        # Step 3: Perform all session management BEFORE creating any tokens.
        allowed_users_raw = config.ALLOWED_USERS or ""
        allowed_users = [u.strip() for u in allowed_users_raw.split(",") if u.strip()]
        if user.username not in allowed_users:
            try:
                MAX_SESSIONS_PER_USER = config.MAX_LOGIN_DEVICES
                current_sessions = UserSession.objects.filter(
                    user=user_with_profile
                ).order_by("first_login_time")
                if current_sessions.count() >= MAX_SESSIONS_PER_USER:
                    oldest_session = current_sessions.first()
                    if oldest_session:
                        oldest_session.delete()
            except Exception as e:
                # This will catch errors if MAX_LOGIN_DEVICES is not set in the DB
                print(f"!!! CONSTANCE CONFIG ERROR: {e} !!!")
                raise serializers.ValidationError(
                    "Server configuration error for session management."
                )

        # Step 4: Create the token and add the session JTI to the access token.
        refresh = RefreshToken.for_user(user)
        jti = refresh.get("jti")
        access_token = refresh.access_token
        access_token["session_jti"] = str(jti)

        # Step 5: Get device info and safely create UserDevice log.
        request = self.context["request"]
        client_ip = get_client_ip(request)  # Use the correct helper function

        device_obj = create_or_update_device(request, user)

        # Step 6: Create the session record with the token's JTI.
        UserSession.objects.create(
            user=user_with_profile,
            jti=jti,
            ip_address=client_ip,  # Use the correct IP
            device=device_obj,
        )

        # Step 7: Manually build the final response data.
        data = {}
        data["refresh_token"] = str(refresh)
        data["access_token"] = str(access_token)
        data["user"] = UserSerializer(
            user_with_profile, context={"request": request}
        ).data

        # Add expiration times
        access_exp_utc = datetime.fromtimestamp(
            refresh.access_token["exp"], tz=timezone.utc
        )
        data["access_token_expiration"] = access_exp_utc.astimezone(ist).strftime(
            "%B %d, %Y, %I:%M:%S %p"
        )
        refresh_exp_utc = datetime.fromtimestamp(refresh["exp"], tz=timezone.utc)
        data["refresh_token_expiration"] = refresh_exp_utc.astimezone(ist).strftime(
            "%B %d, %Y, %I:%M:%S %p"
        )
        # Convert timedelta to total seconds, then divide by 60 to get minutes
        access_minutes = access_timedelta.total_seconds() / 60
        refresh_minutes = refresh_timedelta.total_seconds() / 60

        # Add the lifetime in minutes to your response data
        # math.ceil rounds up to the nearest whole number for a cleaner look
        data["access_lifetime_minutes"] = math.ceil(access_minutes)
        data["refresh_lifetime_minutes"] = math.ceil(refresh_minutes)
        # ✅ Get constance config data (flattened)
        config_data = {
            key: getattr(config, key) for key in constance_settings.CONFIG.keys()
        }

        try:
            subs = (
                UserSubscription.objects.filter(
                    user_id=user.id, status=UserSubscription.SubscriptionStatus.ACTIVE
                )
                .select_related("subscription")
                .prefetch_related("subscription__features")
            )

            expired_subs = (
                UserSubscription.objects.filter(
                    user_id=user.id,
                    status=UserSubscription.SubscriptionStatus.EXPIRED,
                    is_seen=False,
                )
                .select_related("subscription")
                .prefetch_related("subscription__features")
            )

            # Collect features based on subscription state
            features_status = {}

            # Active subscriptions → mark features as True
            for sub in subs:
                for feature in sub.subscription.features.all():
                    features_status[feature.key] = True

            # Expired subscriptions → mark features as False only if not already active
            for sub in expired_subs:
                for feature in sub.subscription.features.all():
                    features_status.setdefault(feature.key, False)

            # If there are no subs or expired_subs, we don’t send features at all
            if features_status:
                data["features"] = [
                    {"key": key, "active": value}
                    for key, value in features_status.items()
                ]
            else:
                data["features"] = []
            data["settings"] = config_data

        except Exception as e:
            print(f"No Subscription {e}")
            data["features"] = []

        return data


class CustomTokenRefreshSerializer(serializers.Serializer):
    """
    This serializer correctly handles the session-aware token refresh.
    It validates the session and ensures the new access token also contains the session_jti.
    """

    refresh = serializers.CharField()

    # --- FIX IS HERE ---
    # Add the missing error messages to this dictionary.
    default_error_messages = {
        "bad_token": "Token is invalid or expired",
        "password_changed": "Your password has been changed. Please log in again.",
        "session_terminated": "This session has been terminated. Please log in again.",
    }

    def validate(self, attrs):
        refresh_token_str = attrs["refresh"]

        try:
            refresh = RefreshToken(refresh_token_str)
        except Exception:
            raise ValidationError(
                self.default_error_messages["bad_token"], code="bad_token"
            )

        jti = refresh.get("jti")
        if not jti:
            raise ValidationError("Invalid token (missing jti).")

        user_id = refresh.payload.get("user_id")
        # Check if a session with this JTI exists in the database
        if not UserSession.objects.filter(jti=jti).exists():
            try:
                user = User.objects.get(id=user_id)

                if user.password_changed_at:
                    token_issued_at = datetime.fromtimestamp(
                        refresh.payload["iat"], tz=timezone.utc
                    )
                    if user.password_changed_at > token_issued_at:
                        raise ValidationError(
                            self.default_error_messages["password_changed"],
                            code="password_changed",
                        )
            except User.DoesNotExist:
                raise ValidationError(
                    self.default_error_messages["bad_token"], code="bad_token"
                )

            # Now this line will work correctly.
            raise ValidationError(
                self.default_error_messages["session_terminated"],
                code="session_terminated",
            )

        # Generate the new access token
        access_token = refresh.access_token
        access_token["session_jti"] = jti

        # Manually build the response data
        data = {
            "access": str(access_token),
            "refresh": str(refresh),
        }

        # Optionally add the new expiration time string
        try:
            ist = ZoneInfo("Asia/Kolkata")
            access_exp_utc = datetime.fromtimestamp(
                access_token["exp"], tz=timezone.utc
            )
            data["access_token_expiration"] = access_exp_utc.astimezone(ist).strftime(
                "%B %d, %Y, %I:%M:%S %p"
            )
        except Exception:
            data["access_token_expiration"] = None

        try:
            subs = (
                UserSubscription.objects.filter(
                    user_id=user_id, status=UserSubscription.SubscriptionStatus.ACTIVE
                )
                .select_related("subscription")
                .prefetch_related("subscription__features")
            )

            expired_subs = (
                UserSubscription.objects.filter(
                    user_id=user_id,
                    status=UserSubscription.SubscriptionStatus.EXPIRED,
                    is_seen=False,
                )
                .select_related("subscription")
                .prefetch_related("subscription__features")
            )

            # Collect features based on subscription state
            features_status = {}

            # Active subscriptions → mark features as True
            for sub in subs:
                for feature in sub.subscription.features.all():
                    features_status[feature.key] = True

            # Expired subscriptions → mark features as False only if not already active
            for sub in expired_subs:
                for feature in sub.subscription.features.all():
                    features_status.setdefault(feature.key, False)

            # If there are no subs or expired_subs, we don’t send features at all
            if features_status:
                data["features"] = [
                    {"key": key, "active": value}
                    for key, value in features_status.items()
                ]
            else:
                data["features"] = []

        except Exception as e:
            print(f"No Subscription {e}")
            data["features"] = []

        config_data = {
            key: getattr(config, key) for key in constance_settings.CONFIG.keys()
        }

        data["settings"] = config_data
        return data


# NOTE: View for custom token and refresh token  ****


# praccel/users/custom_token_view.py


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)

        # REMOVE THE TRY...EXCEPT BLOCK.
        # Let DRF's global exception handler do its job.
        serializer.is_valid(raise_exception=True)

        # Handle the SUCCESS case
        response_payload = {
            "message": "Login successful!",
            "data": serializer.validated_data,
        }
        return Response(response_payload, status=status.HTTP_200_OK)


class CustomTokenRefreshView(TokenRefreshView):
    """
    A custom view for token refreshing that uses the session-aware serializer.
    """

    permission_classes = [AllowAny]
    serializer_class = CustomTokenRefreshSerializer


class LogoutView(APIView):
    # Use your custom permission class here too, to ensure an active session is required to log out.
    permission_classes = (IsAuthenticated, IsSessionActive)

    def post(self, request):
        try:
            refresh_token = request.data["refresh"]
            token = RefreshToken(refresh_token)

            # Get the JTI from the refresh token
            jti = token.get("jti")

            # Find and delete the user session
            UserSession.objects.filter(jti=jti).delete()

            # Optionally blacklist the token if you have that setup,
            # but deleting the session is the key here.

            return Response(
                {"message": "Successfully logged out."},
                status=status.HTTP_200_OK,
            )
        except (TokenError, KeyError, AttributeError):
            # KeyError for missing 'refresh_token'
            # AttributeError for when token has no 'jti'
            # TokenError for invalid token
            return Response(
                {"error": "Invalid or missing refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

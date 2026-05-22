# In praccel/users/permissions.py

from rest_framework.permissions import BasePermission

from .models import UserSession


class IsSessionActive(BasePermission):
    """
    Checks if the session tied to the user's validated access token is still active in the database.
    """

    message = "This session has been terminated. Please log in again."

    def has_permission(self, request, view):
        # IsAuthenticated permission runs first, so we can assume request.user and request.auth exist.
        if not request.user or not request.user.is_authenticated:
            return False

        # 1. Directly access the validated token payload from the request. No need to re-parse headers.
        validated_token = request.auth
        if not validated_token:
            return False

        # 2. Get the session identifier from the validated token.
        # Use 'session_jti' if present, otherwise fall back to 'jti'
        session_jti = validated_token.get("session_jti") or validated_token.get("jti")
        if not session_jti:
            return False

        # 3. The crucial check against the database using the correct jti.
        return UserSession.objects.filter(jti=session_jti).exists()

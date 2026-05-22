from allauth.account import app_settings
from allauth.account.auth_backends import AuthenticationBackend
from allauth.account.utils import filter_users_by_username
from django.contrib.auth import get_user_model

# from django.utils.translation import gettext_lazy as _


class UserAuthenticationBackend(AuthenticationBackend):
    def _authenticate_by_username(self, **credentials):
        username_field = app_settings.USER_MODEL_USERNAME_FIELD
        username = credentials.get("username")
        password = credentials.get("password")

        User = get_user_model()

        if not username_field or username is None or password is None:
            return None
        try:
            # Username query is case insensitive
            user = filter_users_by_username(username).get()
            if self._check_password(user, password):
                return user
        except User.DoesNotExist:
            # On failure, simply return None.
            # Do NOT raise an exception here.
            return None

        # Also return None if the password check fails
        return None

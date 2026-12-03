from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    """
    Allows authentication with either email or username in Django Admin and API login forms.
    Case-insensitive matching for maximum reliability.
    """
    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if not username or not password:
            return None

        username = username.strip()
        user = User.objects.filter(
            Q(email__iexact=username) | Q(username__iexact=username)
        ).first()

        if user is None:
            # Match Django's default authentication timing for an unknown user.
            User().set_password(password)
        elif user.check_password(password) and self.user_can_authenticate(user):
            return user

        return None

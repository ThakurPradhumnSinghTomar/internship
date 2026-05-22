from allauth.account.forms import SignupForm
from allauth.socialaccount.forms import SignupForm as SocialSignupForm
from django import forms
from django.contrib.auth import forms as admin_forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from .models import School, Standard, Student

User = get_user_model()


class UserAdminChangeForm(admin_forms.UserChangeForm):
    class Meta(admin_forms.UserChangeForm.Meta):
        model = User


class UserAdminCreationForm(admin_forms.UserCreationForm):
    """
    Form for User Creation in the Admin Area.
    To change user signup, see UserSignupForm and UserSocialSignupForm.
    """

    class Meta(admin_forms.UserCreationForm.Meta):
        model = User

        error_messages = {
            "username": {"unique": _("This username has already been taken.")}
        }


class UserSignupForm(SignupForm):
    """
    Form that will be rendered on a user sign up section/screen.
    Default fields will be added automatically.
    Check UserSocialSignupForm for accounts created from social.
    """


class UserSocialSignupForm(SocialSignupForm):
    """
    Renders the form when user has signed up using social accounts.
    Default fields will be added automatically.
    See UserSignupForm otherwise.
    """


class BulkPauseForm(forms.Form):
    """
    Form for filtering and selecting students for bulk pause/unpause actions
    """

    # Filter fields
    name_or_username = forms.CharField(
        label="Search by Name/Username",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    standard = forms.ModelChoiceField(
        label="Class/Standard",
        queryset=Standard.objects.all(),
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    school = forms.ModelChoiceField(
        queryset=School.objects.all(),
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    pause_status = forms.ChoiceField(
        label="Current Status",
        choices=(("", "All"), ("paused", "Paused"), ("active", "Active")),
        required=False,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    # Selection field for students
    students = forms.ModelMultipleChoiceField(
        queryset=Student.objects.none(),
        required=False,
        widget=forms.SelectMultiple(attrs={"class": "form-control"}),
        help_text="Hold Ctrl (or Command on Mac) to select multiple students.",
    )

    # Action field for pause/unpause
    action = forms.ChoiceField(
        choices=(
            ("pause", "Pause selected students"),
            ("unpause", "Unpause selected students"),
        ),
        widget=forms.RadioSelect,
        initial="pause",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        data = (
            self.data or self.initial
        )  # This ensures both bound and unbound forms are handled

        name_or_username = data.get("name_or_username", "")
        standard_id = data.get("standard", "")
        school_id = data.get("school", "")
        pause_status = data.get("pause_status", "")

        students_qs = Student.objects.all()

        if name_or_username:
            students_qs = students_qs.filter(
                Q(name__icontains=name_or_username)
                | Q(username__icontains=name_or_username)
            )

        if school_id:
            students_qs = students_qs.filter(school_id=school_id)

        if standard_id:
            students_qs = students_qs.filter(standard_id=standard_id)

        if pause_status:
            is_paused = pause_status == "paused"
            students_qs = students_qs.filter(is_paused=is_paused)

        self.fields["students"].queryset = students_qs

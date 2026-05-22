# praccel/users/admin.py
from django import forms
from django.contrib import admin, messages
from django.contrib.admin import SimpleListFilter, StackedInline
from django.contrib.admin.models import LogEntry
from django.contrib.auth import admin as auth_admin
from django.contrib.auth import get_user_model
from django.db.models import JSONField
from django.forms import Textarea
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from praccel.assignment.api.views import (
    student_assignment_summary,
    teacher_submission_summary,
)
from praccel.users.forms import UserAdminChangeForm, UserAdminCreationForm
from praccel.users.models import (
    PreloadedProfileImage,
    Student,
    Subscription,
    SubscriptionFeature,
    Teacher,
    UserAttributes,
    UserPreferences,
    UserSubscription,
)

from .forms import BulkPauseForm
from .models import CreditUsage, CreditWallet, TeacherCreditWallet, TeacherRecording, TextbookHelpUser, UserDevice, UserSession, YouTubeLink

User = get_user_model()


class TextbookHelpUserInline(admin.StackedInline):
    model = TextbookHelpUser
    can_delete = False
    verbose_name_plural = "Textbook Help Profile"

    # This makes the ManyToMany 'textbooks' field look nice
    filter_horizontal = ("textbooks",)

    classes = ("collapse",)  # This makes it collapsible and closed by default

    # Define the fields to show in the inline
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "textbooks",
                    "school_name",
                    "school_branch",
                    "standard",
                    "section",
                    "address",
                    "location",
                    "expert",
                ),
            },
        ),
    )


class StudentInline(StackedInline):
    model = Student
    fields = [
        "school",
        "actual_school",
        "school_branch",
        "standard",
        "section",
        "reading_standard",
        "roll_no",
        "show_feedback",
        "avg_accuracy",
        "avg_wcpm",
        "avg_prosody",
        "is_paused",
        "audio_auto_play",
    ]
    autocomplete_fields = ["school", "school_branch", "section"]

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        formset.form.base_fields["standard"].label = "Actual Standard"
        return formset


def bulk_pause_view(request):
    """
    Handles the bulk pause/unpause action for students.
    Filters students based on provided criteria and allows bulk actions.
    """
    title = "Bulk Pause/Unpause Students"

    if (
        request.method == "POST"
        and request.headers.get("x-requested-with") == "XMLHttpRequest"
    ):
        # Handle AJAX POST request
        form = BulkPauseForm(request.POST)

        if form.is_valid():
            selected_students = form.cleaned_data.get("students")
            action = form.cleaned_data.get("action")

            if not selected_students:
                return JsonResponse(
                    {"status": "error", "message": "No students selected."}
                )

            # Update pause status based on action
            is_paused = action == "pause"
            count = 0

            for student in selected_students:
                student.is_paused = is_paused
                student.save()
                count += 1

            action_text = "paused" if is_paused else "unpaused"
            return JsonResponse(
                {
                    "status": "success",
                    "message": f"Successfully {action_text} {count} student(s).",
                }
            )
        else:
            return JsonResponse(
                {"status": "error", "message": "Invalid form submission."}
            )

    # Handle GET request
    form = BulkPauseForm(request.GET)

    # Check if any filters are applied
    is_filtered = any(
        filter_val
        for param, filter_val in request.GET.items()
        if param in ["name_or_username", "standard", "school", "pause_status"]
    )
    students_exist = form.fields["students"].queryset.exists() if is_filtered else False

    context = {
        "title": title,
        "form": form,
        "is_filtered": is_filtered,
        "students_exist": students_exist,
    }

    return render(request, "admin/bulk_pause_students.html", context)


# Define your custom URLs
def get_custom_urls():
    return [
        path(
            "users/student/bulk-pause/",
            admin.site.admin_view(bulk_pause_view),
            name="bulk_pause_students",
        ),
        path(
            "reports/teacher-summary/",
            admin.site.admin_view(teacher_submission_summary),
            name="teacher_submission_summary",
        ),
        path(
            "reports/student-summary/",
            admin.site.admin_view(student_assignment_summary),
            name="student_assignment_summary",
        ),
    ]


# Store the original get_urls method
original_get_urls = admin.site.get_urls

# Override the get_urls method to include your custom URLs


def custom_get_urls():
    return get_custom_urls() + original_get_urls()


admin.site.get_urls = custom_get_urls


class TeacherCreditWalletInline(admin.TabularInline):
    model = TeacherCreditWallet
    extra = 0
    readonly_fields = ("remaining_credits", "updated_at")


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    search_fields = ["user__username"]
    inlines = [TeacherCreditWalletInline]


class TeacherInline(StackedInline):
    model = Teacher
    fields = [
        "school",
        "school_branch",
        "assign_all_passages_of_textbook_chapter",
        "number_of_story_passages_for_bulk_assign",
    ]
    autocomplete_fields = ["school", "school_branch"]
    search_fields = ["user__username"]


class UserAttributesInline(admin.StackedInline):
    model = UserAttributes
    can_delete = False


class UserSubscriptionInline(admin.TabularInline):
    """
    Inline admin view to show a user's subscriptions on the User admin page.
    """

    model = UserSubscription
    extra = 0

    # Define which fields to show in the inline table
    fields = (
        "subscription",
        "status",
        "start_date",
        "end_date",
        "is_currently_active",
        "is_seen",
        "referred_by",
    )

    # Make key fields read-only to prevent accidental changes to historical data
    readonly_fields = ("is_currently_active",)

    # Use autocomplete for easy selection of the subscription plan
    autocomplete_fields = ["subscription"]

    # Optional: Add a more descriptive title
    verbose_name_plural = "User's Subscription History"

    def formfield_for_dbfield(self, db_field, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, **kwargs)
        if db_field.name == "is_seen":
            formfield.label = "Hide Expired Cards"  # Custom label
        return formfield


@admin.register(User)
class UserAdmin(auth_admin.UserAdmin):

    form = UserAdminChangeForm
    add_form = UserAdminCreationForm
    fieldsets = (
        (None, {"fields": ("username", "password", "role",)}),
        (
            _("Personal info"),
            {
                "fields": (
                    "name",
                    "email",
                    "phone_1",
                    "phone_2",
                    "other_details",
                    "app_version",
                    "profile_image",
                    "enable_pause_word",
                    "enable_lp_word",
                    "enable_hp_word",
                    "enable_bold_word",
                    "enable_timed_transcript_highlight",
                )
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    # "groups",
                    # "user_permissions",
                ),
            },
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("username", "password1", "password2"),
            },
        ),
        (
            _("Personal info"),
            {
                "fields": (
                    "name",
                    "email",
                    "phone_1",
                    "phone_2",
                    "other_details",
                    "app_version",
                )
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "role",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
    )
    list_display = [
        "username",
        "name",
        "is_superuser",
        "role",
        "has_textbook_help",
    ]
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ["name", "username", "role", "email"]

    def has_textbook_help(self, obj):
        return hasattr(obj, "textbook_help_profile")
    has_textbook_help.boolean = True
    has_textbook_help.short_description = "Textbook Help"

    inlines = [
        UserAttributesInline,
        StudentInline,
        TeacherInline,
        TextbookHelpUserInline,
        UserSubscriptionInline,
    ]


@admin.register(PreloadedProfileImage)
class PreloadedProfileImageAdmin(admin.ModelAdmin):
    list_display = ("display_name", "sequence_order", "is_active", "created_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("display_name",)
    ordering = ("sequence_order",)
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "image",
                    "display_name",
                    "sequence_order",
                    "is_active",
                )
            },
        ),
        (
            _("Timestamps"),
            {
                "fields": ("created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )


@admin.register(SubscriptionFeature)
class SubscriptionFeatureAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "description")
    search_fields = ("name", "key")

    ordering = ("key",)


class SubscriptionForm(forms.ModelForm):
    feature_list_display = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 10,
                "cols": 80,
                "placeholder": "Enter one feature per line:\n• Feature 1\n• Feature 2\n• Feature 3",
                "style": "font-family: monospace;",
            }
        ),
        label="Feature List (one per line)",
        help_text="Enter each feature on a new line. These will be displayed on the frontend.",
    )

    class Meta:
        model = Subscription
        exclude = ["feature_list"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.feature_list:
            self.fields["feature_list_display"].initial = "\n".join(
                self.instance.feature_list
            )

    def save(self, commit=True):
        instance = super().save(commit=False)

        feature_text = self.cleaned_data.get("feature_list_display", "")
        instance.feature_list = [
            line.strip() for line in feature_text.splitlines() if line.strip()
        ]

        if commit:
            instance.save()
            self.save_m2m()

        return instance


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    form = SubscriptionForm
    list_display = ("name", "subscription_type", "price", "duration_days", "is_active")
    list_filter = ("subscription_type", "is_active")
    search_fields = ("name", "description")
    filter_horizontal = ("features",)


@admin.register(UserSubscription)
class UserSubscriptionAdmin(admin.ModelAdmin):
    """
    Admin view for managing all UserSubscription instances.
    """

    list_display = (
        "user",
        "subscription",
        "status",
        "start_date",
        "end_date",
        "is_currently_active",
        "is_seen",
    )
    list_filter = ("status", "subscription__name")
    search_fields = ("user__email", "user__username", "subscription__name")
    autocomplete_fields = ["user", "subscription"]
    actions = ["activate_subscription"]
    list_per_page = 25

    def save_model(self, request, obj, form, change):
        """
        Override save_model to ensure validation is performed before saving.
        This will catch any validation errors and prevent invalid data from being saved.
        """
        try:
            obj.full_clean()  # This calls clean() method
            super().save_model(request, obj, form, change)
        except Exception as e:
            # Re-raise the exception to let Django's error handling display it
            raise

    def activate_subscription(self, request, queryset):
        """
        Admin action to activate selected subscriptions.
        """
        activated_count = 0
        for subscription in queryset:
            # You could add a check here to not reactivate already active ones
            if subscription.status != "active":
                subscription.activate()
                activated_count += 1

        self.message_user(
            request, f"{activated_count} subscriptions were successfully activated."
        )

    activate_subscription.short_description = "Activate selected subscriptions"


class AdminUserFilter(SimpleListFilter):
    title = _("Admin User")
    parameter_name = "user"

    def lookups(self, request, model_admin):
        admin_users = User.objects.filter(is_staff=True)
        return [(user.pk, user.get_username()) for user in admin_users]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(user__pk=self.value())
        return queryset


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    list_display = [
        "action_time",
        "user",
        "object_link",
        "action_flag_readable",
        "change_message",
    ]
    list_filter = [AdminUserFilter, "action_flag"]
    search_fields = ["user__username", "object_repr", "change_message"]
    ordering = ["-action_time"]
    readonly_fields = [f.name for f in LogEntry._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def object_link(self, obj):
        if obj.content_type and obj.object_id:
            try:
                url = reverse(
                    f"admin:{obj.content_type.app_label}_{obj.content_type.model}_change",
                    args=[obj.object_id],
                )
                return format_html('<a href="{}">{}</a>', url, obj.object_repr)
            except:
                return obj.object_repr
        return obj.object_repr

    object_link.short_description = "Object"

    def action_flag_readable(self, obj):
        return {
            1: "Added",
            2: "Changed",
            3: "Deleted",
        }.get(obj.action_flag, "Unknown")

    action_flag_readable.short_description = "Action"


@admin.register(YouTubeLink)
class YouTubeLinkAdmin(admin.ModelAdmin):
    list_display = ("url", "created_at")
    search_fields = ("url",)


@admin.register(UserDevice)
class UserDeviceAdmin(admin.ModelAdmin):
    """
    Admin panel for managing user devices.
    Shows parsed info like browser, OS, and device type
    instead of long raw user-agent strings.
    """

    list_display = (
        "get_username",
        "browser",
        "browser_version",
        "os",
        "device_type",
        "last_known_ip",
        "last_seen",
    )

    list_filter = (
        "browser",
        "os",
        "device_type",
        "user",
    )

    search_fields = (
        "user__username",
        "browser",
        "os",
        "device_type",
        "fingerprint",
        "last_known_ip",
    )

    ordering = ("-last_seen",)

    # Make every field read-only
    readonly_fields = [field.name for field in UserDevice._meta.fields]

    # Show all fields grouped nicely
    fieldsets = (
        ("User & Device Identity", {
            "fields": ("user", "browser", "browser_version", "os", "device_type", "fingerprint")
        }),
        ("Network Info", {
            "fields": ("last_known_ip", "first_seen", "last_seen")
        }),
        ("Push Notifications", {
            "fields": ("fcm_token",)
        }),
        ("Raw User Agent", {
            "classes": ("collapse",),
            "fields": ("raw_user_agent",)
        }),
    )

    @admin.display(description="Username", ordering="user__username")
    def get_username(self, obj):
        return obj.user.username

    def has_add_permission(self, request):
        return False


@admin.register(UserSession)
class UserSessionAdmin(admin.ModelAdmin):
    """
    Admin view for the UserSession model.
    """

    list_display = (
        "get_username",  # CHANGED: Use a specific function for the username
        "get_device_summary",
        "ip_address",
        "formatted_first_login",
        "formatted_last_login",
    )
    list_filter = ("user", "device")
    search_fields = ("user__username", "ip_address",)
    ordering = ("-first_login_time",)

    # NEW: Function to guarantee the username is displayed
    @admin.display(description="Username", ordering="user__username")
    def get_username(self, obj):
        return obj.user.username

    @admin.display(description="Device")
    def get_device_summary(self, obj):
        if not obj.device:
            return "N/A"

        d = obj.device
        return f"{d.browser} {d.browser_version} on {d.os} ({d.device_type})"

    def formatted_first_login(self, obj):
        if obj.first_login_time:
            local_time = timezone.localtime(obj.first_login_time)
            return local_time.strftime("%d %b %Y, %I:%M %p")
        return "N/A"

    formatted_first_login.short_description = "First Login (Local)"
    formatted_first_login.admin_order_field = "first_login_time"

    def formatted_last_login(self, obj):
        if obj.last_login_time:
            local_time = timezone.localtime(obj.last_login_time)
            return local_time.strftime("%d %b %Y, %I:%M %p")
        return "N/A"

    formatted_last_login.short_description = "Last Active (Local)"
    formatted_last_login.admin_order_field = "last_login_time"

    # Making session logs read-only is good practice
    # CHANGED: Use .fields here too for consistency and best practice
    readonly_fields = [field.name for field in UserSession._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return True


@admin.register(CreditWallet)
class CreditWalletAdmin(admin.ModelAdmin):
    list_display = (
        "school_branch",
        "subscription",
        "total_credits",
        "used_credits",
        "remaining_credits",
        "valid_from",
        "valid_until",
        "is_active",
    )
    autocomplete_fields = ("school_branch", "subscription")
    list_filter = ("is_active", "valid_until")
    search_fields = ("school_branch__name",)


@admin.register(CreditUsage)
class CreditUsageAdmin(admin.ModelAdmin):
    list_display = (
        "wallet",
        "teacher",
        "submission",
        "credits_used",
        "used_at",
    )

    list_filter = ("used_at", "teacher")
    search_fields = ("teacher__user__name",)
    readonly_fields = ("used_at",)


@admin.register(TeacherRecording)
class TeacherRecordingAdmin(admin.ModelAdmin):
    # -------- List page --------
    list_display = (
        "id",
        "teacher",
        "reading_content",
        "wallet",
        "score",
        "created_at",
        "audio_preview",
    )

    list_filter = (
        "created_at",
        "wallet",
        "teacher",
    )

    search_fields = (
        "teacher__user__username",
        "teacher__user__email",
        "reading_content__title",
    )

    ordering = ("-created_at",)

    # -------- Detail page --------
    readonly_fields = (
        "created_at",
        "audio_preview",
    )

    fieldsets = (
        ("Basic Info", {
            "fields": (
                "teacher",
                "wallet",
                "reading_content",
                "score",
            )
        }),
        ("Recording Data", {
            "fields": (
                "audio_file",
                "audio_preview",
                "duration",
            )
        }),
        ("Evaluation", {
            "fields": (
                "mistakes",
                "stt_response",
            )
        }),
        ("Metadata", {
            "fields": (
                "created_at",
            )
        }),
    )

    # -------- Audio player --------
    def audio_preview(self, obj):
        if not obj.audio_file:
            return "—"
        return format_html(
            '<audio controls style="width:250px">'
            '<source src="{}" type="audio/mpeg">'
            '</audio>',
            obj.audio_file.url,
        )

    audio_preview.short_description = "Audio"

    # -------- JSON fields UX --------
    formfield_overrides = {
        JSONField: {
            "widget": Textarea(attrs={"rows": 6, "cols": 80})
        },
    }


@admin.register(UserPreferences)
class UserPreferencesAdmin(admin.ModelAdmin):
    list_display = ("user", "show_kannada_meanings", "show_marathi_meanings", "show_urdu_meanings", "show_hindi_meanings", "modified")
    list_filter = ("show_kannada_meanings", "show_marathi_meanings", "show_urdu_meanings", "show_hindi_meanings", "modified")
    search_fields = ("user__username", "user__name")
    readonly_fields = ("created", "modified")
    fieldsets = (
        (None, {
            "fields": ("user",)
        }),
        ("Translation Preferences", {
            "fields": (
                "show_kannada_meanings",
                "show_marathi_meanings",
                "show_urdu_meanings",
                "show_hindi_meanings",
            )
        }),
        ("Metadata", {
            "fields": ("created", "modified"),
            "classes": ("collapse",),
        }),
    )
    
    def save_model(self, request, obj, form, change):
        """
        Override save to ensure preferences are properly saved and committed to database
        """
        # Log what's being saved
        print(f"[UserPreferences Admin] Saving preferences for {obj.user.username}")
        print(f"  show_kannada_meanings: {obj.show_kannada_meanings}")
        print(f"  show_marathi_meanings: {obj.show_marathi_meanings}")
        print(f"  show_urdu_meanings: {obj.show_urdu_meanings}")
        print(f"  show_hindi_meanings: {obj.show_hindi_meanings}")
        
        # Call parent save to save to database
        super().save_model(request, obj, form, change)
        
        # Force refresh from database to verify save
        obj.refresh_from_db()
        print(f"[UserPreferences Admin] After refresh:")
        print(f"  show_kannada_meanings: {obj.show_kannada_meanings}")
        print(f"  show_marathi_meanings: {obj.show_marathi_meanings}")
        print(f"  show_urdu_meanings: {obj.show_urdu_meanings}")
        print(f"  show_hindi_meanings: {obj.show_hindi_meanings}")
        print(f"[UserPreferences Admin] Save completed successfully")



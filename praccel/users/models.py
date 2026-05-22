# praccel/users/models.py
import uuid
from datetime import datetime, time, timedelta

from django.contrib.auth.models import AbstractUser
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Avg, CharField, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_extensions.db.models import TimeStampedModel

from praccel.school.models import School, SchoolBranch, Section, Standard, Textbook


class PreloadedProfileImage(models.Model):
    """
    Preloaded profile images that users can select for their home profile display.
    Admin uploads these images once, and users can select any of them.
    """

    image = models.ImageField(
        upload_to="profile_images/",
        verbose_name=_("Profile Image"),
    )
    display_name = models.CharField(
        max_length=100,
        verbose_name=_("Display Name"),
        help_text=_("Name shown to users when selecting this image"),
    )
    sequence_order = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Sequence Order"),
        help_text=_("Order in which images are displayed to users"),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
        help_text=_("Inactive images will not be shown to users"),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        ordering = ["sequence_order"]
        verbose_name = _("Preloaded Profile Image")
        verbose_name_plural = _("Preloaded Profile Images")

    def __str__(self):
        return self.display_name


class User(AbstractUser):
    """
    Default custom user model for Praccel.
    If adding fields that need to be filled at user signup,
    check forms.SignupForm and forms.SocialSignupForms accordingly.
    """
    ROLE_ADMIN = "admin"
    ROLE_SCHOOL_HEAD = "school_head"
    ROLE_TEACHER = "teacher"
    ROLE_STUDENT = "student"

    ROLE_CHOICES = [
        (ROLE_ADMIN, "Admin"),
        (ROLE_SCHOOL_HEAD, "School Head"),
        (ROLE_TEACHER, "Teacher"),
        (ROLE_STUDENT, "Student"),
    ]

    #: First and last name do not cover name patterns around the globe
    name = CharField(_("Name of User"), max_length=255)
    first_name = None  # type: ignore
    last_name = None  # type: ignore
    phone_1 = models.CharField(
        verbose_name=_("Contact Number 1"), max_length=13, blank=True, null=True
    )
    phone_2 = models.CharField(
        verbose_name=_("Contact Number 2"), max_length=13, blank=True, null=True
    )
    other_details = models.CharField(
        verbose_name=_("Other Details"), max_length=300, blank=True, null=True
    )
    # NOTE: not using these field now -> is_student, is_teacher, is_textbook_help_user
    is_student = models.BooleanField(verbose_name=_("Student"), default=True)
    is_teacher = models.BooleanField(verbose_name=_("Teacher"), default=False)
    is_textbook_help_user = models.BooleanField(
        verbose_name=_("Textbook Help User"), default=False
    )

    role = models.CharField(
        max_length=30,
        choices=ROLE_CHOICES,
        default=ROLE_STUDENT,
        db_index=True,
    )
    app_version = models.CharField(
        verbose_name=_("Installed Application Version"), max_length=20, default="1.0.0"
    )
    enable_bold_word = models.BooleanField(
        verbose_name=_("Enable Bold Word Indices"),
        default=False,
        # help_text=_("Comma-separated word indices to be displayed in bold (e.g., '0,3,7')"),
    )
    enable_hp_word = models.BooleanField(
        verbose_name=_("Enable High Pitch Word Indices"),
        default=False,
        # help_text=_("Comma-separated word indices to be displayed in high pitch (e.g., '0,3,7')"),
    )
    enable_lp_word = models.BooleanField(
        verbose_name=_("Enable Low Pitch Word Indices"),
        default=False,
        # help_text=_("Comma-separated word indices to be displayed in Low pitch (e.g., '0,3,7')"),
    )
    enable_pause_word = models.BooleanField(
        verbose_name=_("Enable Pause Word Indices"),
        default=False,
        # help_text=_("Comma-separated word indices to be displayed in Low pitch (e.g., '0,3,7')"),
    )
    # NOTE: not in use :> we are using textbook_help_profile
    textbook_model_reading = models.BooleanField(
        verbose_name=_("Textbook Model Reading"),
        default=False,
        # help_text=_("Comma-separated word indices to be displayed in Low pitch (e.g., '0,3,7')"),
    )
    enable_timed_transcript_highlight = models.BooleanField(
        verbose_name=_("Enable Timed Transcript Highlight"),
        default=True,
    )
    password_changed_at = models.DateTimeField(null=True, blank=True)
    profile_image = models.ForeignKey(
        PreloadedProfileImage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name=_("Profile Image"),
        help_text=_("User's selected profile image for home display"),
        related_name="users",
    )

    @property
    def user_type(self):
        """
        Backward-compatible alias.
        Frontend still uses user_type,
        but backend truth is role.
        """
        return self.role

    @property
    def school(self):
        return (
            f"{self.teacher.school_branch.name}"
            if self.is_teacher
            else f"{self.student.school_branch.name}"
        )

    @property
    def standard_section(self):
        return (
            self.teacher.standard_sections
            if self.is_teacher
            else [self.student.standard_section]
        )

    @property
    def roll_no(self):
        return self.student.roll_no

    @property
    def student_id(self):
        return self.student.id

    """
    @property
    def max_attempts(self):
        return getattr(self.attributes, 'max_allowed_attempt_counts', 5)
    """
    # Updated the `max_attempts`
    @property
    def max_attempts(self):
        try:
            return (
                self.attributes.max_allowed_attempt_counts
                if hasattr(self, "attributes")
                else 2
            )
        except User.attributes.RelatedObjectDoesNotExist:
            return 2

    def get_absolute_url(self) -> str:
        """Get url for user's detail view.

        Returns:
            str: URL for user detail.

        """
        return reverse("users:detail", kwargs={"username": self.username})

    def __str__(self):
        return self.username

    class Meta:
        ordering = ("name",)


class UserAttributes(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="attributes",
        verbose_name=_("User"),
    )
    max_allowed_attempt_counts = models.IntegerField(
        verbose_name=_("Maximum Allowed Attempt Counts"),
        default=2,
        help_text=_("Maximum number of attempts allowed for recording submission"),
    )

    def __str__(self):
        return f"{self.user.username}'s attributes"

    class Meta:
        verbose_name = _("User Attributes")
        verbose_name_plural = _("User Attributes")


class Student(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="student",
        verbose_name=_("Student"),
    )
    school = models.ForeignKey(
        School,
        on_delete=models.PROTECT,
        related_name="students",
        verbose_name=_("School"),
    )
    actual_school = models.TextField(
        verbose_name=_("Actual School Name"), blank=True, null=True
    )
    school_branch = models.ForeignKey(
        SchoolBranch,
        on_delete=models.PROTECT,
        related_name="students",
        verbose_name=_("School Branch"),
    )
    standard = models.ForeignKey(
        Standard,
        on_delete=models.PROTECT,
        related_name="standard_students",
        verbose_name=_("Standard"),
    )
    reading_standard = models.ForeignKey(
        Standard,
        on_delete=models.PROTECT,
        related_name="reading_standard_students",
        verbose_name=_("Reading Standard"),
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.PROTECT,
        related_name="section_students",
        verbose_name=_("Section"),
    )
    roll_no = models.IntegerField(verbose_name=_("Roll No"), blank=True, null=True)
    show_feedback = models.BooleanField(default=False)
    avg_accuracy = models.FloatField(verbose_name=_("Average Accuracy"), default=0)
    avg_wcpm = models.FloatField(
        verbose_name=_("Average Words Correctly Pronounced Per Minute"),
        default=0,
    )
    avg_prosody = models.FloatField(verbose_name=_("Average Prosody"), default=0)
    is_paused = models.BooleanField(verbose_name=_("Pause Account?"), default=False)
    audio_auto_play = models.BooleanField(
        verbose_name=_("Auto Play Audio"), default=True
    )

    def __str__(self):
        return self.user.name

    @property
    def student_name(self):
        return self.user.name

    @property
    def standard_section(self):
        return f"{self.standard.name}{self.section.name}"

    @property
    def avg_score(self):
        student_scores = self.students_submitted_recordings.filter(
            is_submitted=True
        ).values_list("score", flat=True)
        if student_scores:
            return sum(student_scores) / len(student_scores)
        return 0

    def get_avg_score(self, start_date=None, end_date=None) -> float:
        """
        Get average score for this student with optional date filtering.

        Args:
            start_date (datetime or str, optional): Start date for filtering submissions
            end_date (datetime or str, optional): End date for filtering submissions

        Returns:
            float: Average score for the student
        """
        # Import here to avoid circular imports
        from praccel.classroom.models import SessionStudentSubmissionMap

        # Build base filter for this student
        filters = Q(student=self)

        # Handle date filtering
        if start_date or end_date:
            # Convert string dates to datetime objects if needed
            if isinstance(start_date, str):
                try:
                    start_date = datetime.strptime(start_date, "%Y-%m-%d")
                except ValueError:
                    raise ValueError("start_date must be in YYYY-MM-DD format")

            if isinstance(end_date, str):
                try:
                    end_date = datetime.strptime(end_date, "%Y-%m-%d")
                except ValueError:
                    raise ValueError("end_date must be in YYYY-MM-DD format")

            # Validate date range
            if start_date and end_date and start_date > end_date:
                raise ValueError("start_date cannot be after end_date")

            # Apply date filters
            if start_date:
                filters &= Q(submitted_at__date__gte=start_date)
            if end_date:
                filters &= Q(submitted_at__date__lte=end_date)

        # Calculate student's average score
        student_avg = SessionStudentSubmissionMap.objects.filter(filters).aggregate(
            avg_score=Avg("score")
        )["avg_score"]

        return student_avg or 0.0

    def get_classroom_avg(self, start_date=None, end_date=None):
        from praccel.classroom.models import SessionStudentSubmissionMap

        filters = Q(student__section=self.section)

        if start_date or end_date:
            if isinstance(start_date, str):
                try:
                    start_date = datetime.strptime(start_date, "%Y-%m-%d")
                except ValueError:
                    raise ValueError("start_date must be in YYYY-MM-DD format")

            if isinstance(end_date, str):
                try:
                    end_date = datetime.strptime(end_date, "%Y-%m-%d")
                except ValueError:
                    raise ValueError("end_date must be in YYYY-MM-DD format")

            if start_date and end_date and start_date > end_date:
                raise ValueError("start_date cannot be after end_date")

            if start_date:
                filters &= Q(submitted_at__date__gte=start_date)
            if end_date:
                filters &= Q(submitted_at__date__lte=end_date)

        classroom_avg = SessionStudentSubmissionMap.objects.filter(filters).aggregate(
            avg_score=Avg("score")
        )["avg_score"]

        return classroom_avg or 0.0

    @property
    def get_accuracy_category(self):
        accuracy_category = "Frustration 2 level"
        if 97 <= self.avg_accuracy <= 100:
            accuracy_category = "Independent level"
        elif 90 <= self.avg_accuracy < 97:
            accuracy_category = "Instructional level"
        if 85 <= self.avg_accuracy < 90:
            accuracy_category = "Frustration 1 level"
        return accuracy_category

    class Meta:
        ordering = ("user__name",)
        verbose_name = _("Student")
        verbose_name_plural = _("Students")


class Teacher(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="teacher",
        verbose_name=_("Teacher"),
    )
    school = models.ForeignKey(
        School,
        on_delete=models.PROTECT,
        related_name="teachers",
        verbose_name=_("School"),
    )
    school_branch = models.ForeignKey(
        SchoolBranch,
        on_delete=models.PROTECT,
        related_name="teachers",
        verbose_name=_("School Branch"),
    )
    # Added `assign_all_passages_of_textbook_chapter`
    assign_all_passages_of_textbook_chapter = models.BooleanField(
        verbose_name=_("Assign All Passages of Textbook Chapter"),
        default=False,
        help_text=_(
            "If enabled, all reading contents of a textbook chapter will be assigned. If disabled, only 1 reading passage of a textbook chapter will be assigned."
        ),
    )
    classroom_table_default = models.BooleanField(
        verbose_name=_("Classroom Table Default"),
        default=False,
        help_text=_(
            "If enabled, the classroom table will Classroom Table by default. If disabled, it will show Assignment Table."
        ),
    )
    # Added `number_of_story_passages_for_bulk_assign`
    number_of_story_passages_for_bulk_assign = models.IntegerField(
        verbose_name=_("Number of Story Passages for Bulk Assign"),
        default=1,
        help_text=_("Number of passage assignments to create at once"),
    )

    def __str__(self):
        return self.user.username

    @property
    def standard_sections(self):
        return [sub_tec.standard_section for sub_tec in self.substitute_teachers.all()]

    class Meta:
        verbose_name = _("Teacher")
        verbose_name_plural = _("Teachers")


class SubscriptionFeature(models.Model):
    """
    Defines a single feature that can be included in a subscription plan.
    """

    name = models.CharField(max_length=150, unique=True, verbose_name=_("Feature Name"))
    key = models.SlugField(
        max_length=150,
        unique=True,
        help_text=_("A unique key for programmatic access, e.g., 'read-aloud'"),
        verbose_name=_("Feature Key"),
    )
    description = models.TextField(blank=True, null=True, verbose_name=_("Description"))

    class Meta:
        verbose_name = _("Subscription Feature")
        verbose_name_plural = _("Subscription Features")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Subscription(models.Model):
    """
    Independent Subscription Model with core attributes
    """

    class SubscriptionType(models.TextChoices):
        MONTHLY = "monthly", _("Monthly")
        ANNUAL = "annual", _("Annual")
        QUARTERLY = "quarterly", _("Quarterly")
        LIFETIME = "lifetime", _("Lifetime")

    name = models.CharField(max_length=100, verbose_name=_("Subscription Name"))

    description = models.TextField(
        null=True, blank=True, verbose_name=_("Subscription Description")
    )

    subscription_type = models.CharField(
        max_length=20,
        choices=SubscriptionType.choices,
        default=SubscriptionType.MONTHLY,
        verbose_name=_("Subscription Type"),
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name=_("Subscription Price"),
    )

    features = models.ManyToManyField(
        SubscriptionFeature,
        related_name="subscriptions",
        blank=True,  # Allows a plan to have no features
        verbose_name=_("Subscription Features"),
    )

    feature_list = ArrayField(
        models.CharField(max_length=255),
        default=list,
        blank=True,
        help_text="List of features included in this plan",
    )

    duration_days = models.PositiveIntegerField(
        default=30, verbose_name=_("Subscription Duration in Days")
    )

    is_active = models.BooleanField(
        default=True, verbose_name=_("Is Subscription Plan Active")
    )
    recommanded = models.BooleanField(
        default=False,
        verbose_name=_('Check this to show this plan as a "Recommanded Plan"'),
    )
    plan_sequence_number = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name=_("sequence number to order subscription plans"),
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))

    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated At"))

    class Meta:
        verbose_name = _("Subscription Plan")
        verbose_name_plural = _("Subscription Plans")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["subscription_type"]),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self):
        return f"{self.name} - {self.subscription_type}"


class UserSubscription(models.Model):
    class SubscriptionStatus(models.TextChoices):
        PENDING = "pending", _("Pending")
        ACTIVE = "active", _("Active")
        EXPIRED = "expired", _("Expired")
        CANCELLED = "cancelled", _("Cancelled")

    user = models.ForeignKey(
        "User", on_delete=models.CASCADE, related_name="subscriptions"
    )
    subscription = models.ForeignKey(
        Subscription, on_delete=models.PROTECT, related_name="user_subscriptions"
    )
    status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.PENDING,
    )
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    total_duration_days = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    is_seen = models.BooleanField(default=False)
    referred_by = models.CharField(max_length=255, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    reminder_7d_sent = models.BooleanField(default=False)
    reminder_3d_sent = models.BooleanField(default=False)
    reminder_expiry_sent = models.BooleanField(default=False)
    reminder_post_expiry_sent = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["end_date"]),  # Added index for expiration check
        ]

    def __str__(self):
        return f"{self.user.name} - {self.subscription.name} ({self.status})"

    def clean(self):
        """
        Validate that end_date is not before start_date.
        """
        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValidationError(
                    {
                        "end_date": _(
                            "End date cannot be before start date. "
                            f"Start: {self.start_date}, End: {self.end_date}"
                        )
                    }
                )

    def save(self, *args, **kwargs):
        """
        Automatically set start_date and end_date if not provided.
        """
        # Use timezone-aware "today" (based on current timezone)
        now = timezone.localtime()

        if not self.start_date:
            # Start at 00:00:01 (1 second after midnight)
            today_start = datetime.combine(now.date(), time(0, 0, 1))
            self.start_date = timezone.make_aware(today_start)

        # Handle lifetime subscriptions
        if not self.end_date:
            if (
                hasattr(self.subscription, "subscription_type")
                and self.subscription.subscription_type
                == self.subscription.SubscriptionType.LIFETIME
            ):
                self.end_date = None
            else:
                # Calculate end_date based on duration_days
                duration = getattr(self.subscription, "duration_days", 30)
                end_date = self.start_date + timedelta(days=duration - 1)
                # Set time to 23:59:01
                end_of_day = datetime.combine(end_date.date(), time(23, 59, 1))
                self.end_date = timezone.make_aware(end_of_day)

        # Validate dates before calculating duration
        self.clean()

        if self.start_date and self.end_date:
            delta = self.end_date - self.start_date
            self.total_duration_days = delta.days + 1

        super().save(*args, **kwargs)

    def activate(self):
        """
        Activates the subscription. Call this after a successful payment.
        """
        self.status = self.SubscriptionStatus.ACTIVE
        self.start_date = timezone.now()

        # Handle lifetime subscriptions
        if (
            self.subscription.subscription_type
            == Subscription.SubscriptionType.LIFETIME
        ):
            self.end_date = None  # Or a date 100 years in the future
        else:
            self.end_date = self.start_date + timedelta(
                days=self.subscription.duration_days
            )

        self.save(update_fields=["status", "start_date", "end_date", "updated_at"])

    # This is a good, safe, read-only property
    @property
    def is_currently_active(self):
        """
        Checks if the subscription is factually active right now.
        This is the ONLY check you should use in your permissions.
        """
        if self.status != self.SubscriptionStatus.ACTIVE:
            return False

        # Handle lifetime subscriptions
        if (
            self.end_date is None
            and self.subscription.subscription_type
            == Subscription.SubscriptionType.LIFETIME
        ):
            return True

        # Handle normal, timed subscriptions
        return self.end_date and self.end_date > timezone.now()


class YouTubeLink(models.Model):
    seq_no = models.IntegerField(default=0)
    url = models.URLField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return str(self.seq_no) or self.url


class UserDevice(models.Model):
    """
    Represents a unique physical device used by a user.
    Identified using a fingerprint (browser + os + device type).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="devices")

    # Parsed fields (clean + human readable)
    browser = models.CharField(max_length=50, null=True, blank=True)
    browser_version = models.CharField(max_length=20, null=True, blank=True)
    os = models.CharField(max_length=100, null=True, blank=True)
    device_type = models.CharField(max_length=20, null=True, blank=True)

    # Raw UA for debugging, fingerprinting, and analytics
    raw_user_agent = models.TextField(null=True, blank=True)

    # Unique fingerprint for identifying this device
    fingerprint = models.CharField(max_length=200, null=True, blank=True, db_index=True)

    # FCM token for push notifications
    fcm_token = models.TextField(null=True, blank=True)

    # IP + timestamps
    last_known_ip = models.GenericIPAddressField(null=True, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User Device"
        verbose_name_plural = "User Devices"
        ordering = ["-last_seen"]

    def __str__(self):
        return f"{self.user.username} - {self.browser} on {self.os}"


class UserSession(models.Model):
    """
    Model to store an active user session, now linked to a specific device.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Still link to user for easy querying of all user's sessions
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")

    # NEW: Link to the specific device used for this session
    device = models.ForeignKey(
        UserDevice, on_delete=models.CASCADE, related_name="sessions", null=True
    )

    # This is the crucial link to the JWT. We'll store the token's 'jti' claim here.
    jti = models.UUIDField(
        unique=True, help_text="JWT ID, links this session to a specific token."
    )

    # IP address is specific to the session, not the device
    ip_address = models.GenericIPAddressField()

    # Timestamps for the session itself
    first_login_time = models.DateTimeField(
        auto_now_add=True, help_text="When the session was first created."
    )
    last_login_time = models.DateTimeField(
        auto_now=True,
        help_text="The last time this session was used.",
    )

    class Meta:
        verbose_name = "User Session"
        verbose_name_plural = "User Sessions"
        # Order by creation time to easily find the oldest session to remove
        ordering = ["first_login_time"]

    def __str__(self):
        return f"{self.user.username} on device - {self.first_login_time.strftime('%Y-%m-%d %H:%M')}"


class TextbookHelpUser(models.Model):
    """
    A profile for users who only need textbook help access.
    """

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="textbook_help_profile"
    )

    textbooks = models.ManyToManyField(
        Textbook,
        related_name="help_users_profile",
        verbose_name=_("Textbooks"),
        blank=True,
    )
    usertype = models.CharField(
        verbose_name=_("User Type (Memo)"),
        max_length=255,
        blank=True,
        null=True,
        help_text=_("For info only usertype."),
    )

    school_name = models.CharField(
        verbose_name=_("School Name (Memo)"),
        max_length=255,
        blank=True,
        null=True,
        help_text=_("For info only. Not linked to a real school."),
    )

    school_branch = models.CharField(
        verbose_name=_("School Branch (Memo)"),
        max_length=255,
        blank=True,
        null=True,
        help_text=_("For info only. Not linked to a real branch."),
    )

    standard = models.CharField(
        verbose_name=_("Standard (Memo)"),
        max_length=50,
        blank=True,
        null=True,
        help_text=_("For info only. Not linked to a real standard."),
    )

    section = models.CharField(
        verbose_name=_("Section (Memo)"),
        max_length=50,
        blank=True,
        null=True,
        help_text=_("For info only. Not linked to a real section."),
    )

    address = models.TextField(
        verbose_name=_("Address (Memo)"),
        blank=True,
        null=True,
        help_text=_("For info only. Not linked to a real Address."),
    )

    location = models.CharField(
        verbose_name=_("Location (Memo)"),
        max_length=255,
        blank=True,
        null=True,
        help_text=_("For info only. Not linked to a real Location."),
    )
    expert = models.ForeignKey(
        "assignment.Expert",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="help_users",
        verbose_name=_("Expert"),
    )

    def __str__(self):
        return f"{self.user.username}'s Textbook Help Profile"

    class Meta:
        verbose_name = _("Textbook Help Profile")
        verbose_name_plural = _("Textbook Help Profiles")


class CreditWallet(TimeStampedModel):
    school_branch = models.ForeignKey(SchoolBranch, on_delete=models.CASCADE)
    subscription = models.ForeignKey(UserSubscription, on_delete=models.CASCADE)

    total_credits = models.PositiveIntegerField()
    used_credits = models.PositiveIntegerField(default=0)

    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)

    @property
    def remaining_credits(self):
        return self.total_credits - self.used_credits

    def __str__(self):
        return f"CreditWallet({self.school_branch.name})"


class CreditUsage(models.Model):
    wallet = models.ForeignKey(CreditWallet, on_delete=models.CASCADE)
    teacher = models.ForeignKey("Teacher", on_delete=models.CASCADE)

    submission = models.ForeignKey(
        "classroom.SessionStudentSubmissionMap",
        on_delete=models.CASCADE
    )

    credits_used = models.PositiveSmallIntegerField(default=1)
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("submission",)


class TeacherCreditWallet(models.Model):
    teacher = models.ForeignKey(
        "Teacher",
        on_delete=models.CASCADE,
        related_name="credit_wallets",
    )
    total_credits = models.PositiveIntegerField()
    used_credits = models.PositiveIntegerField(default=0)

    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def remaining_credits(self):
        return (self.total_credits or 0) - (self.used_credits or 0)

    def can_consume(self, amount=1):
        return self.remaining_credits >= amount


class TeacherRecording(models.Model):
    teacher = models.ForeignKey(
        "Teacher",
        on_delete=models.CASCADE,
        related_name="recordings",
    )

    wallet = models.ForeignKey(
        TeacherCreditWallet,
        on_delete=models.PROTECT,
        related_name="recordings",
    )

    reading_content = models.ForeignKey(
        "assignment.ReadingContent",
        on_delete=models.PROTECT,
    )

    audio_file = models.FileField(
        upload_to="teacher_recordings/",
        null=True,
        blank=True,
    )

    duration = models.FloatField(null=True, blank=True)

    score = models.FloatField()
    mistakes = models.JSONField(default=list)

    stt_response = models.JSONField(default=dict)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class UserPreferences(TimeStampedModel):
    """
    Store user preferences for displaying translations
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="translation_preferences",
        verbose_name=_("User"),
    )
    show_kannada_meanings = models.BooleanField(
        default=True,
        verbose_name=_("Show Kannada Meanings"),
    )
    show_marathi_meanings = models.BooleanField(
        default=True,
        verbose_name=_("Show Marathi Meanings"),
    )
    show_urdu_meanings = models.BooleanField(
        default=True,
        verbose_name=_("Show Urdu Meanings"),
    )
    show_hindi_meanings = models.BooleanField(
        default=True,
        verbose_name=_("Show Hindi Meanings"),
    )

    class Meta:
        verbose_name = _("User Translation Preferences")
        verbose_name_plural = _("User Translation Preferences")

    def __str__(self):
        return f"{self.user.username} - Translation Preferences"


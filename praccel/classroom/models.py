from django.core import validators
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.safestring import mark_safe
from django.utils.timezone import now
from django.utils.translation import gettext_lazy as _

from praccel.assignment.models import ReadingContent, ReadingContentWordsMapping
from praccel.school.models import Section, Standard, Textbook, TextbookChapter
from praccel.users.models import Student, Teacher


class ClassroomSession(models.Model):
    CONTENT_TYPE_CHOICES = [
        ("passage", _("Story")),
        ("textbook", _("Textbook")),
        ("drawing", _("Drawing Activity")),
        ("game", _("Speed Math Game")),
    ]
    title = models.CharField(max_length=100)
    section = models.ForeignKey(
        Section,
        on_delete=models.PROTECT,
        related_name="session_section",
        verbose_name=_("Section"),
    )
    standard = models.ForeignKey(
        Standard,
        on_delete=models.PROTECT,
        related_name="session_reading_contents",
        verbose_name=_("Standard"),
    )
    teacher = models.ForeignKey(
        Teacher,
        on_delete=models.CASCADE,
        related_name="sessions",
        verbose_name=_("Teacher"),
    )
    type = models.CharField(
        max_length=10,
        choices=CONTENT_TYPE_CHOICES,
        default="passage",
        verbose_name=_("Content Type"),
    )
    textbook_chapter = models.ForeignKey(
        TextbookChapter,
        on_delete=models.CASCADE,
        related_name="classroom_sessions",
        verbose_name=_("Textbook Chapter"),
        blank=True,
        null=True,
    )
    textbook = models.ForeignKey(
        Textbook,
        on_delete=models.CASCADE,
        related_name="sessions_with_this_book",
        verbose_name=_("Textbook"),
        blank=True,
        null=True,
    )
    story = models.ForeignKey(
        ReadingContent,
        on_delete=models.CASCADE,
        related_name="reading_content",
        verbose_name=_("Reading Content"),
        blank=True,
        null=True,
    )
    reading_standard = models.ForeignKey(
        Standard,
        on_delete=models.PROTECT,
        related_name="sessions_reading_standard",
        verbose_name=_("Reading Standard"),
        help_text=_("Standard of content to read (can be different from class standard)"),
        blank=True,
        null=True,
    )
    start_time = models.DateTimeField(default=now, verbose_name=_("Start Time"))
    end_time = models.DateTimeField(verbose_name=_("End Time"), null=True)
    is_active = models.BooleanField(default=True, verbose_name=_("Is Active"))
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created At"))

    def __str__(self):
        return self.title

    class Meta:
        verbose_name = _("Session")
        verbose_name_plural = _("Sessions")

    def generate_title(self):
        """
        Generates a title in the format:
        'CLR <school_name> <section_name> - <timestamp>'
        """
        school_name = self.teacher.school.name[
            :3
        ].upper()  # Get first 3 letters of the school's name
        section_name = self.section.name  # Get the section name
        standard_name = self.standard.name
        # timestamp = now().strftime("%d/%m/%y %H:%M")  # Get the current timestamp
        return f"CLR {school_name} {standard_name}{section_name}"

    def save(self, *args, **kwargs):
        if not self.title:
            self.title = self.generate_title()  # Use the generate_title function
        super().save(*args, **kwargs)


class SessionStudentSubmissionMap(models.Model):
    session = models.ForeignKey(
        ClassroomSession,
        on_delete=models.CASCADE,
        related_name="submissions",
        verbose_name=_("Session"),
    )
    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name="student_submissions",
        verbose_name=_("Student"),
    )
    reading_content = models.ForeignKey(
        ReadingContent,
        on_delete=models.PROTECT,
        related_name="session_submissions",
        verbose_name=_("Reading Content"),
    )
    submission_file = models.FileField(
        verbose_name=_("Submission File"),
        upload_to="reading_content/session_submissions/",
        validators=[FileExtensionValidator(allowed_extensions=["mp3", "wav", "ogg"])],
        blank=True,
        null=True,
    )
    is_submitted = models.BooleanField(verbose_name=_("Submitted?"), default=False)
    listened_to_expert = models.BooleanField(
        verbose_name=_("Listened to Expert"), default=False
    )
    misspelled_words = models.ManyToManyField(
        ReadingContentWordsMapping,
        related_name="session_submissions_for_words",
        verbose_name=_("Misspelled Words"),
        blank=True,
    )
    wpm = models.FloatField(verbose_name=_("Words Per Minute"), default=0, blank=True)
    intensity = models.FloatField(verbose_name=_("Intensity"), blank=True, null=True)
    pronunciation = models.FloatField(
        verbose_name=_("Pronunciation"), blank=True, null=True
    )
    accuracy = models.FloatField(verbose_name=_("Accuracy"), blank=True, null=True)
    completeness = models.FloatField(
        verbose_name=_("Completeness"), blank=True, null=True
    )
    fluency = models.FloatField(verbose_name=_("Fluency"), blank=True, null=True)
    score = models.FloatField(verbose_name=_("Score"), blank=True, null=True)
    rating = models.IntegerField(verbose_name=_("Rating"), blank=True, null=True)
    review = models.TextField(
        verbose_name=_("Review"), max_length=500, blank=True, null=True
    )
    read_review = models.BooleanField(
        verbose_name=_("Read Review by Student?"), default=False
    )
    review_given_date = models.DateTimeField(
        verbose_name=_("Review Given Date"), blank=True, null=True
    )
    stt_response = models.JSONField(verbose_name=_("Azure Response"), default=dict)
    submitted_at = models.DateTimeField(
        auto_now_add=True, verbose_name=_("Submission Time")
    )
    duration = models.FloatField(
        null=True, blank=True, help_text="Duration of audio in seconds"
    )

    def __str__(self):
        return f"Submission by {self.student.user.username} for {self.session.title}"

    @property
    def mistaken_words(self):
        """Return a list of misspelled words for the submission."""
        return list(self.misspelled_words.values_list("word_content__word", flat=True))

    @property
    def recording_player(self):
        """Provide an HTML audio player for the submitted file."""
        if self.submission_file:
            return mark_safe(
                f"<audio controls><source src='{self.submission_file.url}' type='audio/mpeg'></audio>"
            )
        return _("No recording submitted.")

    @property
    def content(self):
        return self.reading_content.content

    @property
    def student_username(self):
        return self.student.user.username

    class Meta:
        verbose_name = _("Session Student Submission")
        verbose_name_plural = _("Session Student Submissions")
        unique_together = ("session", "student", "reading_content")


class ClassroomVideo(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(help_text="Display order of the video")
    youtube_link = models.URLField()

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order"]
        verbose_name = "Classroom Video"
        verbose_name_plural = "Classroom Videos"

    def __str__(self):
        return f"{self.order}. {self.title}"


class DrawingActivity(models.Model):
    """
    Stores drawing activity results for a session.
    Each record represents a single drawing attempt by a student or group.
    """
    session = models.ForeignKey(
        ClassroomSession,
        on_delete=models.CASCADE,
        related_name="drawing_activities",
        verbose_name=_("Session"),
    )
    teacher = models.ForeignKey(
        Teacher,
        on_delete=models.CASCADE,
        related_name="drawing_activities",
        verbose_name=_("Teacher"),
    )
    level = models.PositiveSmallIntegerField(
        verbose_name=_("Level"),
        help_text=_("Difficulty level of the drawing"),
    )
    shape_name = models.CharField(
        max_length=100,
        verbose_name=_("Shape Name"),
        help_text=_("Name of the shape drawn (e.g., Circle, Triangle, Semi-Circle)"),
    )
    accuracy_score = models.FloatField(
        verbose_name=_("Accuracy Score"),
        validators=[validators.MinValueValidator(0), validators.MaxValueValidator(100)],
        help_text=_("Accuracy percentage (0-100) - how well the shape matches reference"),
    )
    time_spent_seconds = models.PositiveIntegerField(
        verbose_name=_("Time Spent (seconds)"),
        help_text=_("Total time spent on this drawing in seconds"),
    )
    completed_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Completed At"),
    )

    class Meta:
        verbose_name = _("Drawing Activity")
        verbose_name_plural = _("Drawing Activities")
        ordering = ["-completed_at"]
        indexes = [
            models.Index(fields=["session", "teacher"], name="classroom_d_session_850d19_idx"),
            models.Index(fields=["teacher", "-completed_at"], name="classroom_d_teacher_c66046_idx"),
        ]

    def __str__(self):
        return f"Drawing: {self.shape_name} (Level {self.level}) - {self.accuracy_score}%"


class HubGameSession(models.Model):
    """
    Classroom Hub: Game Session for Math Tournaments
    
    Stores complete game state with nested session_data containing
    all rounds, player results, and performance metrics in JSONB format.
    This is independent from GameSession which is used in Classroom Basics.
    """
    STATUS_CHOICES = [
        ("active", _("Active")),
        ("completed", _("Completed")),
        ("abandoned", _("Abandoned")),
    ]
    
    GAME_MODE_CHOICES = [
        ("+", _("Addition")),
        ("-", _("Subtraction")),
        ("x", _("Multiplication")),
        ("÷", _("Division")),
        ("mixed", _("Mixed Operations")),
    ]

    # Core identifiers
    teacher = models.ForeignKey(
        Teacher,
        on_delete=models.CASCADE,
        related_name="hub_game_sessions",
        verbose_name=_("Teacher"),
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.PROTECT,
        related_name="hub_game_sessions",
        verbose_name=_("Section"),
    )
    standard = models.CharField(
        max_length=50,
        verbose_name=_("Standard"),
        help_text=_("Grade/Standard level"),
    )

    # Game configuration
    game_mode = models.CharField(
        max_length=10,
        choices=GAME_MODE_CHOICES,
        verbose_name=_("Game Mode"),
        help_text=_("Mathematical operation type"),
    )
    difficulty = models.PositiveSmallIntegerField(
        verbose_name=_("Difficulty Level"),
        validators=[validators.MinValueValidator(1), validators.MaxValueValidator(10)],
    )
    
    # Session state
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="active",
        verbose_name=_("Status"),
    )
    
    # Participants
    participants = models.JSONField(
        default=list,
        verbose_name=_("Participant IDs"),
        help_text=_("Array of student IDs who participated"),
    )
    
    # Timing
    start_time = models.DateTimeField(
        default=now,
        verbose_name=_("Start Time"),
    )
    end_time = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("End Time"),
    )
    total_duration = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Total Duration (seconds)"),
        help_text=_("Total elapsed time in seconds"),
    )
    
    # Session data - JSONB blob for all tournament results
    session_data = models.JSONField(
        default=dict,
        verbose_name=_("Session Data"),
        help_text=_("Nested blob containing rounds, scores, and performance metrics"),
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("Updated At"),
    )

    class Meta:
        verbose_name = _("Hub Game Session")
        verbose_name_plural = _("Hub Game Sessions")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["teacher", "status"], name="hub_game_teacher_status_idx"),
            models.Index(fields=["section", "-created_at"], name="hub_game_section_date_idx"),
            models.Index(fields=["teacher", "-created_at"], name="hub_game_teacher_date_idx"),
        ]

    def __str__(self):
        return f"Game Session {self.id}: {self.get_game_mode_display()} (Lvl {self.difficulty}) - {self.status}"


class GameSession(models.Model):
    """
    Stores a single Speed Math game session with multiple players.
    Each game session represents one complete game match.
    """
    OPERATION_CHOICES = [
        ("+", _("Addition")),
        ("-", _("Subtraction")),
        ("x", _("Multiplication")),
        ("÷", _("Division")),
        ("mixed", _("Mixed Operations")),
    ]

    session = models.ForeignKey(
        ClassroomSession,
        on_delete=models.CASCADE,
        related_name="game_sessions",
        verbose_name=_("Session"),
    )
    teacher = models.ForeignKey(
        Teacher,
        on_delete=models.CASCADE,
        related_name="game_sessions",
        verbose_name=_("Teacher"),
    )
    operation_mode = models.CharField(
        max_length=10,
        choices=OPERATION_CHOICES,
        verbose_name=_("Operation Mode"),
        help_text=_("Type of math operations in the game"),
    )
    level = models.PositiveSmallIntegerField(
        verbose_name=_("Level"),
        help_text=_("Difficulty level of the game"),
    )
    number_of_players = models.PositiveSmallIntegerField(
        verbose_name=_("Number of Players"),
        validators=[validators.MinValueValidator(1)],
    )
    total_game_time_seconds = models.PositiveIntegerField(
        verbose_name=_("Total Game Time (seconds)"),
        help_text=_("Duration from game start to finish (when all players completed)"),
    )
    session_start_date = models.DateTimeField(
        default=now,
        verbose_name=_("Session Start Date"),
        help_text=_("Date and time when the game session started"),
    )
    session_end_date = models.DateTimeField(
        default=now,
        verbose_name=_("Session End Date"),
        help_text=_("Date and time when the game session ended"),
    )
    completed_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Completed At"),
    )

    class Meta:
        verbose_name = _("Game Session")
        verbose_name_plural = _("Game Sessions")
        ordering = ["-completed_at"]
        indexes = [
            models.Index(fields=["session", "teacher"], name="classroom_g_session_0a1080_idx"),
            models.Index(fields=["teacher", "-completed_at"], name="classroom_g_teacher_4de344_idx"),
        ]

    def __str__(self):
        return f"Game: {self.get_operation_mode_display()} (Level {self.level}) - {self.number_of_players} players"


class GamePlayerResult(models.Model):
    """
    Stores individual player results within a game session.
    Multiple records per GameSession (one per player).
    """
    game_session = models.ForeignKey(
        GameSession,
        on_delete=models.CASCADE,
        related_name="player_results",
        verbose_name=_("Game Session"),
    )
    player_name = models.CharField(
        max_length=150,
        verbose_name=_("Player Name"),
    )
    rank = models.PositiveSmallIntegerField(
        verbose_name=_("Rank"),
        help_text=_("Final rank/position of the player (1st, 2nd, etc.)"),
    )
    correct_answers = models.PositiveSmallIntegerField(
        default=0,
        verbose_name=_("Correct Answers"),
    )
    wrong_answers = models.PositiveSmallIntegerField(
        default=0,
        verbose_name=_("Wrong Answers"),
    )
    finish_time_seconds = models.PositiveIntegerField(
        verbose_name=_("Finish Time (seconds)"),
        help_text=_("Time taken by this player to complete/finish the game"),
    )

    class Meta:
        verbose_name = _("Game Player Result")
        verbose_name_plural = _("Game Player Results")
        ordering = ["rank"]
        unique_together = ("game_session", "player_name")
        indexes = [
            models.Index(fields=["game_session", "rank"], name="classroom_g_game_se_5801db_idx"),
        ]

    def __str__(self):
        return f"{self.player_name} - Rank {self.rank} (Game: {self.game_session.id})"


class GameVehicle(models.Model):
    """
    Stores the primary configuration for each operation mode vehicle.
    Examples: Car Race (Addition), Boat Race (Subtraction), Train Race (Multiplication), etc.
    
    Each vehicle represents a themed game mode with customizable variants (colors, styles).
    """
    OPERATION_MODE_CHOICES = [
        ("addition", _("Addition")),
        ("subtraction", _("Subtraction")),
        ("multiplication", _("Multiplication")),
        ("division", _("Division")),
        ("mixed", _("Mixed Operations")),
    ]
    
    id = models.UUIDField(
        primary_key=True,
        default=__import__('uuid').uuid4,
        editable=False,
        verbose_name=_("ID"),
    )
    operation_mode = models.CharField(
        max_length=20,
        choices=OPERATION_MODE_CHOICES,
        unique=True,
        db_index=True,
        verbose_name=_("Operation Mode"),
        help_text=_("E.g., 'addition', 'subtraction', 'multiplication', 'division', 'mixed'"),
    )
    display_name = models.CharField(
        max_length=100,
        verbose_name=_("Display Name"),
        help_text=_("E.g., 'Car Race', 'Boat Race', 'Train Race'"),
    )
    base_rotation = models.IntegerField(
        default=0,
        verbose_name=_("Base Rotation (degrees)"),
        help_text=_("CSS rotation offset for the vehicle asset"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _("Game Vehicle")
        verbose_name_plural = _("Game Vehicles")
        ordering = ["operation_mode"]
        indexes = [
            models.Index(fields=["operation_mode"]),
            models.Index(fields=["is_active"]),
        ]
    
    def __str__(self):
        return f"{self.display_name} ({self.get_operation_mode_display()})"


class VehicleVariant(models.Model):
    """
    Stores the actual assets for each vehicle variant (color, style, decoration).
    Examples: Red Speedster, Blue Voyager, Golden Racer, etc.
    
    Each variant contains image URLs served from CDN (S3/CloudFront).
    Multiple variants per vehicle allow different player choices.
    """
    id = models.UUIDField(
        primary_key=True,
        default=__import__('uuid').uuid4,
        editable=False,
        verbose_name=_("ID"),
    )
    vehicle = models.ForeignKey(
        GameVehicle,
        on_delete=models.CASCADE,
        related_name="variants",
        verbose_name=_("Vehicle"),
    )
    variant_name = models.CharField(
        max_length=100,
        verbose_name=_("Variant Name"),
        help_text=_("E.g., 'Red Speedster', 'Blue Voyager', 'Golden Flash'"),
    )
    image_url = models.FileField(
        upload_to="vehicle_images/",
        verbose_name=_("Image"),
        help_text=_("Upload vehicle image asset (WebP/SVG recommended, 256x256px)"),
    )
    thumbnail_url = models.FileField(
        upload_to="vehicle_thumbnails/",
        verbose_name=_("Thumbnail"),
        help_text=_("Upload thumbnail for selection screens (64x64px recommended)"),
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Enable/disable this variant without deletion"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _("Vehicle Variant")
        verbose_name_plural = _("Vehicle Variants")
        unique_together = ["vehicle", "variant_name"]
        ordering = ["vehicle", "variant_name"]
        indexes = [
            models.Index(fields=["vehicle", "is_active"]),
            models.Index(fields=["is_active"]),
        ]
    
    def __str__(self):
        return f"{self.vehicle.display_name} - {self.variant_name}"


class DrawingAnimation(models.Model):
    """
    Stores animation variants for the Shape Drawing activity.
    Each shape can have 5-6 animation variants that play when students complete drawing tasks.
    """
    ANIMATION_TYPE_CHOICES = [
        ("video", _("Video [MP4]")),
        ("gif", _("GIF Image")),
        ("lottie", _("Lottie Animation")),
    ]

    # Shape identification
    shape_key = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name=_("Shape Key"),
        help_text=_("Must match frontend identifier (e.g., 'Circle', 'Square', 'Octagon-H')"),
    )
    
    # Animation variant details
    variant_name = models.CharField(
        max_length=150,
        verbose_name=_("Variant Name"),
        help_text=_("Descriptive name (e.g., 'Neon Glow', 'Bounce', 'Particle Burst')"),
    )
    
    animation_type = models.CharField(
        max_length=20,
        choices=ANIMATION_TYPE_CHOICES,
        default="video",
        verbose_name=_("Animation Type"),
    )
    
    # Asset management
    asset_url = models.FileField(
        upload_to='drawing_animations/',
        verbose_name=_("Asset File"),
        help_text=_("Upload the animation asset file (GIF, MP4, WebM, JSON, etc.)"),
    )
    
    asset_duration_seconds = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name=_("Duration (seconds)"),
        help_text=_("Length of animation in seconds"),
    )
    
    # Scoring thresholds
    min_score = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[validators.MinValueValidator(0), validators.MaxValueValidator(100)],
        verbose_name=_("Minimum Score (%)"),
        help_text=_("Minimum accuracy percentage required to trigger (optional)"),
    )
    
    max_score = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[validators.MinValueValidator(0), validators.MaxValueValidator(100)],
        verbose_name=_("Maximum Score (%)"),
        help_text=_("Maximum accuracy threshold for this variant (optional)"),
    )
    
    # Ordering and sequencing
    sequence_order = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Sequence Order"),
        help_text=_("Display/selection order among variants (0 = first)"),
    )
    
    # Activation and scoring
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this animation is currently available"),
    )
    
    # Metadata
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("Updated At"),
    )

    class Meta:
        verbose_name = _("Drawing Animation")
        verbose_name_plural = _("Drawing Animations")
        ordering = ["shape_key", "sequence_order"]
        indexes = [
            models.Index(fields=["shape_key", "is_active"], name="drawing_anim_shape_active_idx"),
            models.Index(fields=["is_active", "sequence_order"], name="drawing_anim_active_seq_idx"),
        ]
        unique_together = ("shape_key", "variant_name")

    def __str__(self):
        return f"{self.shape_key} - {self.variant_name}" + (" [INACTIVE]" if not self.is_active else "")

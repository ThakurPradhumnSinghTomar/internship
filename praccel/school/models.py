# praccel/school/models.py
from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from django_extensions.db.models import ActivatorModel, TimeStampedModel

from praccel.core.models import City, Country, State
from praccel.school.utils import content_directory_path_textbook


# Create your models here.
class School(ActivatorModel, TimeStampedModel):
    name = models.CharField(verbose_name=_("School Name"), max_length=100)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("School")
        verbose_name_plural = _("Schools")


class Standard(ActivatorModel, TimeStampedModel):
    academic_year = models.IntegerField(verbose_name=_("Academic Year"))
    name = models.IntegerField(
        verbose_name=_("Standard Level"),
        db_index=True,  # Good for performance on an ordered field.
    )

    def __str__(self):
        return f"{self.name} ({self.academic_year})"

    class Meta:
        verbose_name = _("Standard")
        verbose_name_plural = _("Standards")


class SchoolBranch(ActivatorModel, TimeStampedModel):
    SYLLABUS_CHOICES = (
        ("SB", "State Board (SB)"),
        ("CBSE", "Central Board of Secondary Education (CBSE)"),
        ("ICSE", "Indian Certificate of Secondary Education (ICSE)"),
    )
    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="school_branches",
        verbose_name=_("School"),
    )
    name = models.CharField(verbose_name=_("School Branch Name"), max_length=200)
    address = models.TextField(verbose_name=_("Address"), max_length=500)
    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="country_school_branches",
        verbose_name=_("Country"),
    )
    state = models.ForeignKey(
        State,
        on_delete=models.PROTECT,
        related_name="state_school_branches",
        verbose_name=_("State"),
    )
    city = models.ForeignKey(
        City,
        on_delete=models.PROTECT,
        related_name="city_school_branches",
        verbose_name=_("City"),
    )
    syllabus = models.CharField(
        verbose_name=_("Syllabus"), max_length=5, choices=SYLLABUS_CHOICES
    )
    standards = models.ManyToManyField(
        Standard,
        related_name="standards_school_branches",
        through="Section",
        through_fields=("school_branch", "standard"),
        verbose_name=_("Standards"),
    )
    use_credit = models.BooleanField(
        default=False,
        help_text="If false, credit wallet is bypassed and billing is handled externally"
    )

    def __str__(self):
        return f"{self.school.name} - {self.name}"

    class Meta:
        verbose_name = _("School Branch")
        verbose_name_plural = _("School Branches")


class SectionTextbookPreference(models.Model):
    section = models.ForeignKey("Section", on_delete=models.CASCADE)
    textbook = models.ForeignKey("Textbook", on_delete=models.CASCADE)
    assignment_default = models.BooleanField(
        default=False,
        verbose_name=_("Default Assignment Textbook"),
        blank=True,
        null=True,
    )
    classroom_default = models.BooleanField(
        default=False,
        verbose_name=_("Default Classroom Textbook"),
        blank=True,
        null=True,
    )

    class Meta:
        unique_together = ("section", "textbook")

    def __str__(self):
        return f"{self.section} - {self.textbook} (Pref: {self.assignment_default or self.classroom_default})"


class StudentTextbookPreference(models.Model):
    section = models.ForeignKey("Section", on_delete=models.CASCADE)
    textbook = models.ForeignKey("Textbook", on_delete=models.CASCADE)
    student = models.ForeignKey(
        "users.Student",
        on_delete=models.CASCADE,
        related_name="student_textbook_preferences",
    )
    student_default = models.BooleanField(
        default=False, verbose_name=_("Default Textbook"), blank=True, null=True
    )

    class Meta:
        unique_together = ("section", "textbook", "student")

    def __str__(self):
        return f"{self.section} - {self.textbook} (Pref: {self.student_default})"


class Section(ActivatorModel, TimeStampedModel):
    LANGUAGE_PRIORITY_CHOICES = (
        ("0", "Not Applicable"),
        ("1", "First Language"),
        ("2", "Second Language"),
        ("3", "Third Language"),
    )
    school_branch = models.ForeignKey(
        SchoolBranch,
        on_delete=models.CASCADE,
        related_name="school_sections",
        verbose_name=_("School Branch"),
    )
    standard = models.ForeignKey(
        Standard,
        on_delete=models.CASCADE,
        related_name="sections",
        verbose_name=_("Standard"),
    )
    teachers = models.ManyToManyField(
        "users.Teacher",
        related_name="teacher_sections",
        through="SubstituteTeacher",
        through_fields=("section", "teacher"),
        verbose_name=_("Teachers"),
    )
    name = models.CharField(verbose_name=_("Section Name"), max_length=10)
    textbook = models.ManyToManyField(
        "Textbook",
        related_name="textbook_sections",
        through="SectionTextbookPreference",
        through_fields=("section", "textbook"),
        verbose_name=_("Textbooks"),
        blank=True,
    )

    # Added `show_textbook` field
    show_textbook = models.BooleanField(
        verbose_name=_("Assign Textbook"), default=False
    )
    classroom_reading_limit = models.IntegerField(
        verbose_name=_("Classroom Reading"), default=1
    )
    language_priority = models.CharField(
        verbose_name=_("Language Priority"),
        max_length=1,
        choices=LANGUAGE_PRIORITY_CHOICES,
        default=0,
    )
    # Added `expert` field
    expert = models.ForeignKey(
        "assignment.Expert",
        on_delete=models.SET_NULL,
        related_name="sections",
        verbose_name=_("Expert"),
        null=True,
        blank=True,
    )

    def __str__(self):
        return f"{self.school_branch} ({self.standard.name}{self.name})"

    class Meta:
        verbose_name = _("Section")
        verbose_name_plural = _("Sections")


class SubstituteTeacher(models.Model):
    section = models.ForeignKey(
        Section,
        on_delete=models.PROTECT,
        related_name="section_substitute_teachers",
        verbose_name=_("Student"),
    )
    teacher = models.ForeignKey(
        "users.Teacher",
        on_delete=models.PROTECT,
        related_name="substitute_teachers",
        verbose_name=_("Teacher"),
    )
    is_substitute_teacher = models.BooleanField(
        verbose_name=_("Substitute Teacher"), default=False
    )

    def __str__(self):
        return self.teacher.user.username

    @property
    def standard_section(self):
        return f"{self.section.standard.name}{self.section.name}"

    class Meta:
        verbose_name = _("Substitute Teacher")
        verbose_name_plural = _("Substitute Teachers")


class Textbook(ActivatorModel, TimeStampedModel):
    standard = models.ForeignKey(
        Standard,
        on_delete=models.PROTECT,
        related_name="textbooks",
        verbose_name=_("Standard"),
    )
    name = models.CharField(verbose_name=_("Textbook Name"), max_length=200)
    display_name = models.CharField(max_length=200, blank=True, null=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Textbook")
        verbose_name_plural = _("Textbooks")


class TextbookChapter(ActivatorModel, TimeStampedModel):
    TEXTBOOK_CHAPTER_TYPE_CHOICES = [
        ("poem", _("Poem")),
        ("prose", _("Prose")),
    ]

    textbook = models.ForeignKey(
        "Textbook",
        on_delete=models.CASCADE,
        related_name="chapters",
        verbose_name=_("Textbook"),
    )
    title = models.CharField(verbose_name=_("Chapter Title"), max_length=255)
    type = models.CharField(
        max_length=5,
        choices=TEXTBOOK_CHAPTER_TYPE_CHOICES,
        verbose_name=_("Chapter Type"),
    )
    sequence_number = models.IntegerField(
        verbose_name=_("Sequence Number"),
        help_text=_("Order in which the chapter should appear"),
    )

    def __str__(self):
        return f"{self.title} ({self.get_type_display()})"

    class Meta:
        verbose_name = _("Textbook Chapter")
        verbose_name_plural = _("Textbook Chapters")
        ordering = ["sequence_number"]  # Add default ordering


# ============================================================================
# TEXTBOOK Q&A SYSTEM MODELS
# ============================================================================


class ChapterHeading(models.Model):
    """
    Groups related topics within a TextbookChapter.
    Example: Chapter "The Squirrel" → Heading "About Author"
    """
    chapter = models.ForeignKey(
        TextbookChapter,
        on_delete=models.CASCADE,
        related_name="headings",
        verbose_name=_("Chapter"),
        db_index=True,  # Index for filtering by chapter in admin
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Order"),
        help_text=_("Display order of this heading in the chapter"),
    )
    title = models.CharField(
        max_length=255,
        verbose_name=_("Heading Title"),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this heading is active and visible"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'school_chapterheading'
        verbose_name = _("Chapter Heading")
        verbose_name_plural = _("Chapter Headings")
        ordering = ["chapter", "order"]
        unique_together = ("chapter", "order")
        indexes = [
            models.Index(fields=["chapter", "order"], name="sch_hd_ch_ord_idx"),
        ]

    def __str__(self):
        return f"{self.chapter.title} → {self.title}"


class ChapterSubheading(models.Model):
    """
    Further subdivides a ChapterHeading.
    Example: Heading "About Author" → Subheading "Early Life"
    """
    heading = models.ForeignKey(
        ChapterHeading,
        on_delete=models.CASCADE,
        related_name="subheadings",
        verbose_name=_("Heading"),
        db_index=True,  # Index for filtering by heading in admin
    )
    chapter = models.ForeignKey(
        TextbookChapter,
        on_delete=models.CASCADE,
        related_name="all_subheadings",
        verbose_name=_("Chapter"),
        help_text=_("Denormalized for query performance"),
        editable=False,
        db_index=True,  # Index for filtering by chapter in admin
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Order"),
        help_text=_("Display order of this subheading"),
    )

    def save(self, *args, **kwargs):
        """Auto-sync chapter from heading.chapter to maintain data consistency."""
        if self.heading and self.heading.chapter:
            self.chapter = self.heading.chapter
        super().save(*args, **kwargs)
    title = models.CharField(
        max_length=255,
        verbose_name=_("Subheading Title"),
    )
    image = models.ImageField(
        blank=True,
        null=True,
        upload_to="subheadings/images/",
        verbose_name=_("Subheading Image"),
        help_text=_("Optional image for subheading"),
    )
    options = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Options"),
        help_text=_("Optional options/choices for this subheading"),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this subheading is active and visible"),
    )
    grid_type = models.BooleanField(
        default=False,
        verbose_name=_("Grid Type"),
        help_text=_("Whether to use grid layout for this subheading"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'school_chaptersubheading'
        verbose_name = _("Chapter Subheading")
        verbose_name_plural = _("Chapter Subheadings")
        ordering = ["heading", "order"]
        unique_together = ("heading", "order")
        indexes = [
            models.Index(fields=["heading", "order"], name="sch_shd_hd_ord_idx"),
            models.Index(fields=["chapter", "heading"], name="sch_shd_ch_hd_idx"),
        ]

    def __str__(self):
        return f"{self.heading.title} → {self.title}"


class Question(models.Model):
    """
    Base question model for all question types.
    Supports: qa, fill, mcq, tf, match, image_exp
    """
    QUESTION_TYPE_CHOICES = [
        ("qa", _("Question & Answer")),
        ("fill", _("Fill in the Blank")),
        ("mcq", _("Multiple Choice")),
        ("tf", _("True / False")),
        ("match", _("Matching")),
        ("image_exp", _("Image Explanation")),
        ("grid", _("Grid Type")),
        ("instructions", _("Instructions")),
        ("subquestion", _("Sub-Question")),
    ]
    
    DIFFICULTY_CHOICES = [
        ("easy", _("Easy")),
        ("medium", _("Medium")),
        ("hard", _("Hard")),
    ]

    subheading = models.ForeignKey(
        ChapterSubheading,
        on_delete=models.CASCADE,
        related_name="questions",
        verbose_name=_("Subheading"),
        db_index=True,  # Index for filtering by subheading in admin
    )
    chapter = models.ForeignKey(
        TextbookChapter,
        on_delete=models.CASCADE,
        related_name="all_questions",
        verbose_name=_("Chapter"),
        help_text=_("Denormalized for query performance"),
        db_index=True,  # Index for filtering by chapter in admin
    )
    question_number = models.PositiveIntegerField(
        verbose_name=_("Question Number"),
        help_text=_("Display order in subheading"),
    )
    question_type = models.CharField(
        max_length=15,
        choices=QUESTION_TYPE_CHOICES,
        verbose_name=_("Question Type"),
        db_index=True,
    )
    question_text = models.TextField(
        verbose_name=_("Question Text"),
    )
    question_text_linebreak = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Question Text with Formatting"),
        help_text=_("HTML/markdown formatted version with linebreaks"),
    )
    question_audio = models.FileField(
        blank=True,
        null=True,
        upload_to='questions/audio/',
        verbose_name=_('Question Audio'),
        help_text=_('Optional audio file for question'),
    )
    answer_text = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Answer Text"),
    )
    answer_text_linebreak = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Answer Text with Formatting"),
        help_text=_("HTML/markdown formatted version with linebreaks"),
    )
    answer_audio = models.FileField(
        blank=True,
        null=True,
        upload_to='questions/audio/answers/',
        verbose_name=_('Answer Audio'),
        help_text=_('Optional audio file for answer explanation'),
    )
    explanation = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Explanation"),
        help_text=_("Detailed explanation for the answer"),
    )
    marks = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Marks"),
    )
    difficulty = models.CharField(
        max_length=10,
        choices=DIFFICULTY_CHOICES,
        default="medium",
        verbose_name=_("Difficulty Level"),
        db_index=True,
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this question is active and visible"),
    )
    hint = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Hint"),
    )
    hint_image = models.ImageField(
        blank=True,
        null=True,
        upload_to='questions/hints/',
        verbose_name=_('Hint Image'),
        help_text=_('Optional image for the hint'),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'school_question'
        verbose_name = _("Question")
        verbose_name_plural = _("Questions")
        ordering = ["subheading", "question_number"]
        unique_together = ("subheading", "question_number")
        indexes = [
            models.Index(fields=["chapter", "question_type"]),
            models.Index(fields=["chapter", "marks"]),
            models.Index(fields=["chapter", "difficulty"]),
        ]

    def _normalize_choice(self, value, choices):
        """
        Convert display name to code if needed.
        Accepts both code format (qa, mcq) and display name format (Question & Answer, Multiple Choice).
        """
        if not value:
            return value
        
        from django.utils.encoding import force_str
        
        value_str = force_str(value).strip()
        
        # Create a mapping of display names to codes by forcing translation strings
        display_to_code = {force_str(display).strip(): code for code, display in choices}
        
        # If value is already a code, return it
        codes = [code for code, _ in choices]
        if value_str in codes:
            return value_str
        
        # If value matches a display name, convert to code
        if value_str in display_to_code:
            return display_to_code[value_str]
        
        # Return original value (will fail validation if invalid)
        return value_str

    def save(self, *args, **kwargs):
        """Auto-sync chapter from subheading.chapter to maintain data consistency and normalize choice formats."""
        if self.subheading and self.subheading.chapter:
            self.chapter = self.subheading.chapter
        
        # Normalize question_type to accept both code and display name
        self.question_type = self._normalize_choice(self.question_type, self.QUESTION_TYPE_CHOICES)
        
        # Normalize difficulty to accept both code and display name
        self.difficulty = self._normalize_choice(self.difficulty, self.DIFFICULTY_CHOICES)
        
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Q{self.question_number}: {self.question_text[:50]}..."

    def get_child_data(self):
        """
        Returns question-type-specific child data.
        Usage in serializers and templates for flexible rendering.
        Returns empty collections for irrelevant question types.
        """
        if self.question_type == "mcq":
            return {"options": list(self.options.all()) if self.pk else []}
        elif self.question_type == "tf":
            return {"options": list(self.options.all()) if self.pk else []}
        elif self.question_type == "match":
            if self.pk:
                return {
                    "left_items": list(self.match_left_items.all()),
                    "right_items": list(self.match_right_items.all()),
                    "matches": list(self.match_answers.all()),
                }
            return {"left_items": [], "right_items": [], "matches": []}
        elif self.question_type == "image_exp":
            return {"images": list(self.answer_images.all()) if self.pk else []}
        elif self.question_type == "grid":
            return {"grid_rows": list(self.grid_rows.all()) if self.pk else []}
        return {}


class Option(models.Model):
    """
    Options for MCQ and True/False questions.
    """
    OPTION_LETTER_CHOICES = [
        (1, "A"),
        (2, "B"),
        (3, "C"),
        (4, "D"),
        (5, "E"),
        (6, "F"),
    ]

    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="options",
        verbose_name=_("Question"),
        limit_choices_to={"question_type__in": ["mcq", "tf"]},
        db_index=True,  # Index for inline filtering
    )
    option_number = models.PositiveIntegerField(
        choices=OPTION_LETTER_CHOICES,
        verbose_name=_("Option Letter"),
    )
    option_text = models.CharField(
        max_length=500,
        verbose_name=_("Option Text"),
    )
    is_correct = models.BooleanField(
        default=False,
        verbose_name=_("Is Correct Answer?"),
    )
    explanation = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Explanation"),
        help_text=_("Optional explanation for this answer choice"),
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Display Order"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_option'
        verbose_name = _("Option")
        verbose_name_plural = _("Options")
        ordering = ["question", "option_number"]
        unique_together = ("question", "option_number")

    def __str__(self):
        letter = dict(self.OPTION_LETTER_CHOICES).get(self.option_number, "?")
        return f"{letter}. {self.option_text[:40]}..."


class MatchLeft(models.Model):
    """
    Left side items for Matching questions.
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="match_left_items",
        verbose_name=_("Question"),
        limit_choices_to={"question_type": "match"},
        db_index=True,  # Index for inline filtering
    )
    item_number = models.PositiveIntegerField(
        verbose_name=_("Item Number"),
    )
    item_text = models.CharField(
        max_length=500,
        verbose_name=_("Item Text"),
    )
    image = models.ImageField(
        blank=True,
        null=True,
        upload_to="questions/match/left/",
        verbose_name=_("Item Image"),
        help_text=_("Optional image for this match item"),
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Display Order"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_matchleft'
        verbose_name = _("Matching Left Item")
        verbose_name_plural = _("Matching Left Items")
        ordering = ["question", "item_number"]
        unique_together = ("question", "item_number")

    def __str__(self):
        return f"L{self.item_number}. {self.item_text[:40]}..."


class MatchRight(models.Model):
    """
    Right side items for Matching questions.
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="match_right_items",
        verbose_name=_("Question"),
        limit_choices_to={"question_type": "match"},
        db_index=True,  # Index for inline filtering
    )
    item_number = models.PositiveIntegerField(
        verbose_name=_("Item Number"),
    )
    item_text = models.CharField(
        max_length=500,
        verbose_name=_("Item Text"),
    )
    image = models.ImageField(
        blank=True,
        null=True,
        upload_to="questions/match/right/",
        verbose_name=_("Item Image"),
        help_text=_("Optional image for this match item"),
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Display Order"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_matchright'
        verbose_name = _("Matching Right Item")
        verbose_name_plural = _("Matching Right Items")
        ordering = ["question", "item_number"]
        unique_together = ("question", "item_number")

    def __str__(self):
        return f"R{self.item_number}. {self.item_text[:40]}..."


class MatchAnswer(models.Model):
    """
    Defines correct matching pairs between left and right items.
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="match_answers",
        verbose_name=_("Question"),
        limit_choices_to={"question_type": "match"},
        db_index=True,  # Index for inline filtering
    )
    left_item = models.ForeignKey(
        MatchLeft,
        on_delete=models.CASCADE,
        verbose_name=_("Left Item"),
    )
    right_item = models.ForeignKey(
        MatchRight,
        on_delete=models.CASCADE,
        verbose_name=_("Right Item"),
    )
    pair_number = models.PositiveIntegerField(
        verbose_name=_("Pair Number"),
    )
    image = models.ImageField(
        blank=True,
        null=True,
        upload_to="questions/match/pairs/",
        verbose_name=_("Pair Image"),
        help_text=_("Optional image for this matched pair"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_matchanswer'
        verbose_name = _("Matching Pair")
        verbose_name_plural = _("Matching Pairs")
        ordering = ["question", "pair_number"]
        unique_together = ("question", "pair_number")

    def clean(self):
        """Validate that left_item and right_item belong to the matched question."""
        from django.core.exceptions import ValidationError
        errors = {}
        
        if self.left_item and self.left_item.question != self.question:
            errors['left_item'] = _("Left item must belong to the selected question.")
        
        if self.right_item and self.right_item.question != self.question:
            errors['right_item'] = _("Right item must belong to the selected question.")
        
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Pair {self.pair_number}: {self.left_item.item_text[:20]}... ↔ {self.right_item.item_text[:20]}..."


class QuestionAnswerImage(models.Model):
    """
    Handles multiple images for answer explanations.
    Accessed via: question.answer_images.all()
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="answer_images",
        verbose_name=_("Question"),
        db_index=True,  # Index for inline filtering
    )
    image = models.ImageField(
        upload_to="questions/answers/",
        verbose_name=_("Answer Image"),
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Display Order"),
    )
    alt_text = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        verbose_name=_("Alt Text"),
        help_text=_("For accessibility and SEO"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_questionanswerimage'
        verbose_name = _("Question Answer Image")
        verbose_name_plural = _("Question Answer Images")
        ordering = ["question", "order"]
        unique_together = ("question", "order")

    def __str__(self):
        return f"Image {self.order} for Q{self.question.question_number}"


class QuestionAnswerVideo(models.Model):
    """
    Handles multiple videos for answer explanations.
    Accessed via: question.answer_videos.all()
    """
    VIDEO_TYPE_CHOICES = [
        ("mp4", _("MP4")),
        ("webm", _("WebM")),
        ("ogg", _("Ogg")),
        ("mov", _("MOV")),
        ("avi", _("AVI")),
        ("mkv", _("MKV")),
        ("flv", _("FLV")),
        ("wmv", _("WMV")),
        ("m4v", _("M4V")),
    ]
    
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="answer_videos",
        verbose_name=_("Question"),
        db_index=True,  # Index for inline filtering
    )
    video = models.FileField(
        upload_to="questions/answers/videos/",
        verbose_name=_("Answer Video"),
        validators=[FileExtensionValidator(
            allowed_extensions=['mp4', 'webm', 'ogg', 'mov', 'avi', 'mkv', 'flv', 'wmv', 'm4v'],
            message=_("Only video files are allowed")
        )],
    )
    video_type = models.CharField(
        max_length=10,
        choices=VIDEO_TYPE_CHOICES,
        verbose_name=_("Video Type"),
        help_text=_("Format of the video file"),
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Display Order"),
    )
    title = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        verbose_name=_("Video Title"),
        help_text=_("Optional title for the video"),
    )
    description = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Video Description"),
        help_text=_("Optional description for the video"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_questionanswervideo'
        verbose_name = _("Question Answer Video")
        verbose_name_plural = _("Question Answer Videos")
        ordering = ["question", "order"]
        unique_together = ("question", "order")

    def __str__(self):
        return f"Video {self.order} for Q{self.question.question_number}"


class QuestionImage(models.Model):
    """
    Handles multiple images for questions.
    One Question can have Many QuestionImages.
    Accessed via: question.images.all()
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="images",
        verbose_name=_("Question"),
        db_index=True,  # Index for inline filtering
    )
    image = models.ImageField(
        upload_to="questions/images/",
        verbose_name=_("Question Image"),
        help_text=_("Image for this question"),
    )
    order = models.PositiveIntegerField(
        verbose_name=_("Display Order"),
        help_text=_("Display sequence of this image"),
    )
    alt_text = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        verbose_name=_("Alt Text"),
        help_text=_("For accessibility and SEO"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_questionimage'
        verbose_name = _("Question Image")
        verbose_name_plural = _("Question Images")
        ordering = ["question", "order"]
        unique_together = ("question", "order")

    def __str__(self):
        return f"Image {self.order} for Q{self.question.question_number}"


class GridRow(models.Model):
    """
    Represents a single row in a Grid Type question.
    Each row can have multiple cells with different content.
    Accessed via: question.grid_rows.all()
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="grid_rows",
        verbose_name=_("Question"),
        limit_choices_to={"question_type": "grid"},
        db_index=True,  # Index for inline filtering
    )
    row_order = models.PositiveIntegerField(
        verbose_name=_("Row Order"),
        help_text=_("Display order of this row (1, 2, 3...)"),
    )
    heading = models.BooleanField(
        default=False,
        verbose_name=_("Heading"),
        help_text=_("Whether this row is a heading row"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_gridrow'
        verbose_name = _("Grid Row")
        verbose_name_plural = _("Grid Rows")
        ordering = ["question", "row_order"]
        constraints = [
            models.UniqueConstraint(
                fields=["question", "row_order"],
                name="sch_uq_gr_per_q"
            ),
        ]
        indexes = [
            models.Index(
                fields=["question", "row_order"],
                name="gridrow_question_order_idx"
            ),
        ]

    def clean(self):
        """Validate row_order is >= 1."""
        from django.core.exceptions import ValidationError
        if self.row_order < 1:
            raise ValidationError({"row_order": _("Row order must be >= 1")})

    def save(self, *args, **kwargs):
        """Validate before saving."""
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Row {self.row_order} (Q{self.question.question_number})"


class GridCell(models.Model):
    """
    Represents a single cell within a GridRow.
    Each cell can contain text, image, and audio with reveal behavior options.
    Accessed via: grid_row.cells.all()
    
    Validation:
    - column_number must be >= 1
    - At least one of text, image, or audio must be provided
    """
    row = models.ForeignKey(
        GridRow,
        on_delete=models.CASCADE,
        related_name="cells",
        verbose_name=_("Row"),
        db_index=True,  # Index for inline filtering
    )
    column_number = models.PositiveIntegerField(
        verbose_name=_("Column Number"),
        help_text=_("Column position in the grid (1, 2, 3...)"),
    )
    
    # Cell content
    text = models.TextField(
        blank=True,
        verbose_name=_("Cell Text"),
        help_text=_("Text content for this cell"),
    )
    image = models.ImageField(
        blank=True,
        null=True,
        upload_to="questions/grid/cells/",
        verbose_name=_("Cell Image"),
        help_text=_("Optional image for this cell"),
    )
    audio = models.FileField(
        blank=True,
        null=True,
        upload_to="questions/grid/audio/",
        verbose_name=_("Cell Audio"),
        help_text=_("Optional audio file for this cell"),
    )
    
    # Display options
    underline_text = models.BooleanField(
        default=False,
        verbose_name=_("Underline Text"),
        help_text=_("Whether to underline the text initially"),
    )
    
    # Reveal behavior (what happens when cell is revealed)
    hidden_text = models.TextField(
        blank=True,
        verbose_name=_("Hidden Text"),
        help_text=_("Text to show when cell is revealed (e.g., answer to fill-in-the-blank)"),
    )
    reveal_underline = models.BooleanField(
        default=False,
        verbose_name=_("Reveal Underline"),
        help_text=_("Whether to underline text upon reveal"),
    )
    reveal_circle = models.BooleanField(
        default=False,
        verbose_name=_("Reveal Circle"),
        help_text=_("Whether to draw a circle around content upon reveal"),
    )
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_gridcell'
        verbose_name = _("Grid Cell")
        verbose_name_plural = _("Grid Cells")
        ordering = ["row", "column_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["row", "column_number"],
                name="sch_uq_gc_per_row"
            ),
        ]
        indexes = [
            models.Index(
                fields=["row", "column_number"],
                name="school_gridcell_row_column_idx"
            ),
        ]

    def clean(self):
        """Validate cell content and column_number."""
        from django.core.exceptions import ValidationError
        errors = {}
        
        if self.column_number < 1:
            errors["column_number"] = _("Column number must be >= 1")
        
        # At least one content type must be provided
        if not self.text and not self.image and not self.audio:
            errors["_content"] = _(
                "At least one of text, image, or audio must be provided"
            )
        
        if errors:
            raise ValidationError(errors)
    
    def save(self, *args, **kwargs):
        """Validate before saving."""
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        preview = self.text[:30] if self.text else "(image/audio)"
        return f"Col {self.column_number}: {preview}... (Row {self.row.row_order})"


# ============================================================================
# SUB-QUESTION AND SUB-ANSWER MODELS (For Sub-Question Type)
# ============================================================================

class SubQuestion(models.Model):
    """
    Represents a sub-question linked to a parent question of type "subquestion".
    Each sub-question can have multiple answers.
    Accessed via: question.subquestions.all()
    """
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="subquestions",
        verbose_name=_("Parent Question"),
        limit_choices_to={"question_type": "subquestion"},
        db_index=True,
    )
    question_number = models.PositiveIntegerField(
        verbose_name=_("Sub-Question Number"),
        help_text=_("Display order of sub-questions (1, 2, 3...)"),
    )
    text = models.TextField(
        verbose_name=_("Sub-Question Text"),
        help_text=_("Content of this sub-question"),
    )
    answer_text = models.TextField(
        verbose_name=_("Sub-Answer Text"),
        help_text=_("Answer/explanation for this sub-question"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_subquestion'
        verbose_name = _("Sub-Question")
        verbose_name_plural = _("Sub-Questions")
        ordering = ["question", "question_number"]
        unique_together = ("question", "question_number")
        indexes = [
            models.Index(
                fields=["question", "question_number"],
                name="sq_q_num_idx"
            ),
        ]

    def __str__(self):
        return f"Sub-Q {self.question_number}: {self.text[:30]}... (Q{self.question.question_number})"


class SubAnswer(models.Model):
    """
    Represents an answer to a sub-question.
    Each sub-question can have multiple answers (for multi-select scenarios).
    Accessed via: subquestion.subanswers.all()
    """
    subquestion = models.ForeignKey(
        SubQuestion,
        on_delete=models.CASCADE,
        related_name="subanswers",
        verbose_name=_("Sub-Question"),
        db_index=True,
    )
    answer_number = models.PositiveIntegerField(
        verbose_name=_("Answer Number"),
        help_text=_("Display order of answers (1, 2, 3...)"),
    )
    text = models.TextField(
        verbose_name=_("Answer Text"),
        help_text=_("Content of this answer"),
    )
    is_correct = models.BooleanField(
        default=False,
        verbose_name=_("Is Correct"),
        help_text=_("Mark as correct answer"),
    )
    explanation = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Explanation"),
        help_text=_("Optional explanation for this answer"),
    )
    image = models.ImageField(
        blank=True,
        null=True,
        upload_to="questions/subanswer/",
        verbose_name=_("Answer Image"),
        help_text=_("Optional image for this answer"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'school_subanswer'
        verbose_name = _("Sub-Answer")
        verbose_name_plural = _("Sub-Answers")
        ordering = ["subquestion", "answer_number"]
        unique_together = ("subquestion", "answer_number")
        indexes = [
            models.Index(
                fields=["subquestion", "answer_number"],
                name="sa_sq_num_idx"
            ),
        ]

    def __str__(self):
        status = "✓" if self.is_correct else "✗"
        return f"{status} Answer {self.answer_number}: {self.text[:30]}... (Sub-Q{self.subquestion.question_number})"


# ============================================================================
# COLORING FEASIBILITY TESTING MODELS
# ============================================================================

class ColoringQuestion(models.Model):
    """
    Coloring question template for feasibility testing.
    Each question stores a template image that users will color.
    Users can submit their own colored version.
    """
    STATUS_CHOICES = [
        ('not_checked', 'Not Checked'),
        ('accept', 'Accept'),
        ('reject', 'Reject'),
    ]
    
    id = models.AutoField(primary_key=True)
    title = models.CharField(
        verbose_name=_("Question Title"),
        max_length=255,
        help_text=_("Question heading/instruction for coloring task")
    )
    template_image = models.ImageField(
        verbose_name=_("Template Image"),
        upload_to='coloring_templates/',
        help_text=_("The original template image that users will color")
    )
    colored_image = models.ImageField(
        verbose_name=_("Colored Image"),
        upload_to='coloring_submissions/',
        blank=True,
        null=True,
        help_text=_("User's submitted colored image (overwrites previous)")
    )
    status = models.CharField(
        verbose_name=_("Status"),
        max_length=20,
        choices=STATUS_CHOICES,
        default='not_checked',
        help_text=_("Admin review status of the submission")
    )
    created_at = models.DateTimeField(
        verbose_name=_("Created At"),
        auto_now_add=True
    )
    updated_at = models.DateTimeField(
        verbose_name=_("Updated At"),
        auto_now=True
    )
    
    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"
    
    class Meta:
        db_table = 'school_coloringquestion'
        verbose_name = _("[Testing] Coloring Question")
        verbose_name_plural = _("[Testing] Coloring Questions")
        ordering = ['-created_at']

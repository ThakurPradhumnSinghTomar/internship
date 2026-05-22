# praccel/assignment/models.py
import uuid
from datetime import datetime

from django.conf import settings
from django.core.validators import (
    FileExtensionValidator,
    MaxValueValidator,
    MinValueValidator,
)
from django.db import models
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django_extensions.db.models import ActivatorModel, TimeStampedModel

from praccel.assignment.utils import content_directory_path
from praccel.school.models import Section, Standard, TextbookChapter
from praccel.users.models import Student


# Create your models here.
class Assignment(TimeStampedModel):
    TYPE_CHOICES = (
        ("reading", "Reading"),
        ("passage", "Passage"),
        ("quiz", "Quiz"),
        ("textbook", "Textbook"),
    )

    code = models.CharField(
        verbose_name=_("Assignment Code"),
        max_length=100,
        unique=True,
        blank=True,
        null=True,
    )
    academic_year = models.IntegerField(
        verbose_name=_("Academic Year"), null=True  # Allow null for existing records
    )
    standard = models.ForeignKey(
        Standard,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name=_("Standard"),
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.PROTECT,
        related_name="section_assignments",
        verbose_name=_("Section"),
    )
    teacher = models.ForeignKey(
        "users.Teacher",
        on_delete=models.PROTECT,
        related_name="teacher_assignments",
        verbose_name=_("Teacher"),
    )
    students = models.ManyToManyField(
        "users.Student",
        related_name="student_assignments",
        verbose_name=_("Teacher"),
        through="StudentReadingContentMap",
        through_fields=("assignment", "student"),
    )
    type = models.CharField(
        verbose_name=_("Assignment Type"),
        max_length=10,
        choices=TYPE_CHOICES,
        default="reading",
    )
    given_date = models.DateTimeField(
        verbose_name=_("Assignment Given Date"), auto_now_add=True
    )
    reading_contents = models.ManyToManyField(
        "ReadingContent",
        related_name="reading_content_assignments",
        verbose_name=_("Reading Contents"),
    )

    @property
    def submitted_counts(self):
        return self.assignment_submitted_recordings.filter(is_submitted=True).count()

    @property
    def students_counts(self):
        return self.students.count()

    @property
    def status(self):
        if self.students.count() == self.submitted_counts:
            return "Completed"
        elif self.submitted_counts == 0:
            return "Assigned"
        else:
            return "In Progress"

    @property
    def standard_name(self):
        return self.standard.name

    @property
    def section_name(self):
        return self.section.name

    def __str__(self):
        return self.code

    def generate_code(self):
        year = datetime.now().year
        school = self.section.school_branch.school.name[:3].upper()
        syllabus = self.section.school_branch.syllabus[:2]
        location = self.section.school_branch.address[:3].upper()
        standard = int(self.standard.name)
        section = self.section.name
        section = section.ljust(2, "0") if "-" not in section else section

        # Get the latest assignment code for this year/school/standard/section
        latest_assignment = (
            Assignment.objects.filter(
                code__startswith=f"{year}{school}{syllabus}{location}{standard:02d}{section}"
            )
            .order_by("-code")
            .first()
        )

        if latest_assignment:
            # Extract the counter from the latest code and increment it
            counter = int(latest_assignment.code[-3:]) + 1
        else:
            counter = 1

        self.code = (
            f"{year}{school}{syllabus}{location}{standard:02d}"
            f"{section}{counter:03d}"
        )

    def save(self, **kwargs):
        if not self.code:
            self.generate_code()
        if not self.academic_year and self.standard:
            # Copy academic_year from Standard when creating new assignment
            self.academic_year = self.standard.academic_year
        super().save(**kwargs)

    def assign(self, standard, section, type):
        students = Student.objects.filter(
            section=section, standard__name=standard, is_paused=False
        )

        reading_contents = ReadingContent.objects.filter(
            standard__name__in=students.values_list(
                "reading_standard__name", flat=True
            ),
            type=type,
            active=True,
        ).order_by("sequence_number")

        for student in students:
            student_previous_reading_content = (
                student.assignment_wise_reading_contents.filter(
                    reading_content__type=type
                ).last()
            )

            if student_previous_reading_content:
                previous_wcpm = (
                    student_previous_reading_content.reading_content.wcpm_map
                )
                if (
                    previous_wcpm.standard == student.reading_standard
                    and previous_wcpm.min_wcpm
                    <= student.avg_wcpm
                    < previous_wcpm.max_wcpm
                ):
                    # Find next available active content
                    reading_content = reading_contents.filter(
                        wcpm_map__standard__name=int(student.reading_standard.name),
                        wcpm_map__min_wcpm__lte=student.avg_wpcm,
                        wcpm_map__max_wcpm__gt=student.avg_wcpm,
                        sequence_number__gt=student_previous_reading_content.reading_content.sequence_number,
                    ).first()
            else:
                # Get first active content
                reading_content = reading_contents.filter(
                    wcpm_map__standard__name=int(student.reading_standard.name),
                    wcpm_map__min_wcpm__lte=student.avg_wpcm,
                    wcpm_map__max_wcpm__gt=student.avg_wcpm,
                ).first()

            if reading_content:
                self.reading_contents.add(reading_content)
                StudentReadingContentMap.objects.create(
                    student=student, assignment=self, reading_content=reading_content
                )

        self.save()

    def assign_textbook(self, standard, section, textbook_chapter):
        students = Student.objects.filter(
            section=section, standard__name=standard, is_paused=False
        )

        reading_contents = ReadingContent.objects.filter(
            standard__name__in=students.values_list(
                "reading_standard__name", flat=True
            ),
            type="textbook",
            active=True,  # Only get active reading contents
        )

        # Keep track of assigned reading contents in this assignment batch
        assigned_reading_contents = set()

        for student in students:
            student_previous_reading_content = (
                student.assignment_wise_reading_contents.filter(
                    reading_content__textbook_chapter=textbook_chapter
                ).last()
            )

            if student_previous_reading_content:
                # Find next available active sequence number
                next_sequence = (
                    student_previous_reading_content.reading_content.sequence_number + 1
                )
                available_contents = (
                    reading_contents.filter(
                        textbook_chapter=textbook_chapter,
                        sequence_number__gte=next_sequence,
                    )
                    .exclude(
                        id__in=assigned_reading_contents  # Exclude already assigned contents
                    )
                    .order_by("sequence_number")
                )

                reading_content = available_contents.first()

                # If no next sequence found, get first active and unassigned reading content
                if not reading_content:
                    reading_content = (
                        reading_contents.filter(
                            textbook_chapter=textbook_chapter,
                        )
                        .exclude(id__in=assigned_reading_contents)
                        .order_by("sequence_number")
                        .first()
                    )
            else:
                # No previous content, get first active and unassigned reading content
                reading_content = (
                    reading_contents.filter(
                        textbook_chapter=textbook_chapter,
                    )
                    .exclude(id__in=assigned_reading_contents)
                    .order_by("sequence_number")
                    .first()
                )

            if reading_content:
                assigned_reading_contents.add(
                    reading_content.id
                )  # Track this assignment
                self.reading_contents.add(reading_content)
                StudentReadingContentMap.objects.create(
                    student=student, assignment=self, reading_content=reading_content
                )
        self.save()

    class Meta:
        verbose_name = _("Assignment")
        verbose_name_plural = _("Assignments")
        ordering = ("-given_date",)


class ReadingContentWCPMMapping(TimeStampedModel):
    standard = models.ForeignKey(
        to=Standard,
        on_delete=models.CASCADE,
        related_name="reading_contend_wcpm_mappings",
    )
    min_wcpm = models.FloatField(verbose_name=_("Minimum WCPM"))
    max_wcpm = models.FloatField(verbose_name=_("Maximum WCPM"))
    max_words = models.IntegerField(verbose_name=_("Upto Words"))
    upload_to = models.CharField(
        max_length=255,
        default="",
        blank=True,
        null=True,
        help_text=_("Provide path for upload Reading Content Expert Audio."),
    )

    def __str__(self):
        return f"{self.standard.name} - Upto {self.max_words} Words"

    class Meta:
        verbose_name = _("Reading Content WCPM Mapping")
        verbose_name_plural = _("Reading Content WCPM Mappings")
        unique_together = ("standard", "min_wcpm", "max_wcpm", "max_words")


class ReadingContent(TimeStampedModel):
    CONTENT_TYPE_CHOICES = [
        ("passage", _("Story")),
        ("textbook", _("Textbook")),
    ]
    LOCALE_LANG_CHOICES = [
        ("en-US", _("American English")),
        ("en-IN", _("Indian English")),
    ]
    active = models.BooleanField(
        verbose_name=_("Active"),
        default=True,
        help_text=_(
            "Indicates if this reading content is active and available for assignments"
        ),
    )
    trial = models.BooleanField(
        verbose_name=_("Trial"),
        default=False,
        help_text=_("Indicates if this reading content is to shown in trial pages"),
    )
    highlight_mismatch = models.BooleanField(
        null=True,
        blank=True,
        default=None
    )
    highlight_enabled = models.BooleanField(
        default=True,
    )
    textbook_listening = models.BooleanField(
        verbose_name=_("Textbook Listening"),
        default=False,
        help_text=_(
            "Check for large passage only. If you uncheck, passages will still be available for assigning and classroom reading."
        ),
    )
    locale_language = models.CharField(
        verbose_name=_("Locale Language"),
        max_length=10,
        choices=LOCALE_LANG_CHOICES,
        default="en-US",
        help_text=_("Select the locale language for Speech-to-Text conversion"),
    )
    title = models.CharField(verbose_name=_("Title"), max_length=100)
    content = models.TextField(verbose_name=_("Content"), max_length=1000)
    # Added `algorithm` field
    algorithm = models.CharField(
        verbose_name=_("Algorithm"), max_length=100, blank=True, null=True
    )
    # Added `algorithm_details` field
    algorithm_details = models.CharField(
        verbose_name=_("Algorithm Details"), max_length=150, blank=True, null=True
    )
    line_breaks = models.CharField(
        verbose_name=_("Content Line Breaks"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    bold_word_indices = models.CharField(
        verbose_name=_("Bold Word Indices"),
        max_length=255,
        help_text=_(
            "Comma-separated word indices to be displayed in bold (e.g., '0,3,7')"
        ),
        blank=True,
        null=True,
    )
    hp_word_indices = models.CharField(
        verbose_name=_("High Pitch Word Indices"),
        max_length=255,
        help_text=_(
            "Comma-separated word indices to be displayed in high pitch (e.g., '0,3,7')"
        ),
        blank=True,
        null=True,
    )
    lp_word_indices = models.CharField(
        verbose_name=_("Low Pitch Word Indices"),
        max_length=255,
        help_text=_(
            "Comma-separated word indices to be displayed in Low pitch (e.g., '0,3,7')"
        ),
        blank=True,
        null=True,
    )
    pause_word_indices = models.CharField(
        verbose_name=_("Pause Word Indices"),
        max_length=255,
        # help_text=_("Comma-separated word indices to be displayed in Low pitch (e.g., '0,3,7')"),
        blank=True,
        null=True,
    )
    wcpm_map = models.ForeignKey(
        ReadingContentWCPMMapping,
        on_delete=models.PROTECT,
        related_name="reading_contents_by_wcpm",
        verbose_name=_("WCPM Mapping"),
        blank=True,
        null=True,
    )
    # Commented `expert_audio` field
    """
    expert_audio = models.FileField(
        verbose_name=_("Expert Audio"),
        upload_to= content_directory_path,
        max_length=200,
        validators=[
            FileExtensionValidator(allowed_extensions=settings.ALLOWED_AUDIO_EXTENSIONS)
        ],
    )
    """
    standard = models.ForeignKey(
        "school.Standard",
        on_delete=models.PROTECT,
        related_name="reading_contents",
        verbose_name=_("Standard"),
    )
    page_number = models.IntegerField(
        verbose_name=_("Page Number"), blank=True, null=True
    )
    # Commented `expert_name` field
    """
    expert_name = models.CharField(
        verbose_name=_("Expert Name"), max_length=50, default="Olivia"
    )
    """
    sequence_number = models.IntegerField(verbose_name=_("Sequence Number"))
    words = models.ManyToManyField(
        "WordContent",
        through="ReadingContentWordsMapping",
        through_fields=("reading_content", "word_content"),
        related_name="words_reading_contents",
        verbose_name=_("Words in Content"),
    )

    textbook_chapter = models.ForeignKey(
        TextbookChapter,
        on_delete=models.CASCADE,
        related_name="reading_contents",
        verbose_name=_("Textbook Chapter"),
        blank=True,
        null=True,
    )

    type = models.CharField(
        max_length=10,
        choices=CONTENT_TYPE_CHOICES,
        default="passage",
        verbose_name=_("Content Type"),
    )
    sub_chapter_number = models.IntegerField(
        null=True,
        blank=True,
        help_text="Set null for story passage, set a number for textbook passage",
    )

    sub_chapter_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="This field for textbook passage null for story passage",
    )
    explanation = models.TextField(
        verbose_name=_("Explanation of Content in English"),
        null=True,
        blank=True,
        help_text=_("Write a short explanation for the reading content."),
    )
    explanation_line_breaks = models.CharField(
        verbose_name=_("Linebreaks for Explanation of Content in English"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    explanation_of_content_kannada = models.TextField(
        verbose_name=_("Explanation of Content in Kannada"),
        null=True,
        blank=True,
        help_text=_("Write the explanation of the content in Kannada."),
    )
    explanation_of_content_kannada_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Explanation of Content in Kannada"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    explanation_of_content_marathi = models.TextField(
        verbose_name=_("Explanation of Content in Marathi"),
        null=True,
        blank=True,
        help_text=_("Write the explanation of the content in Marathi."),
    )
    explanation_of_content_marathi_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Explanation of Content in Marathi"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    italics_indices = models.CharField(
        verbose_name=_("Italics indices"),
        max_length=255,
        help_text=_(
            "Comma-separated indices for italic words (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    content_translation_kannada = models.TextField(
        verbose_name=_("Content Translation in Kannada"),
        null=True,
        blank=True,
        help_text=_("Write the Kannada translation for the reading content."),
    )
    content_translation_kannada_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Content Translation in Kannada"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    content_translation_marathi = models.TextField(
        verbose_name=_("Content Translation in Marathi"),
        null=True,
        blank=True,
        help_text=_("Write the Marathi translation for the reading content."),
    )
    content_translation_marathi_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Content Translation in Marathi"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    content_translation_urdu = models.TextField(
        verbose_name=_("Content Translation in Urdu"),
        null=True,
        blank=True,
        help_text=_("Write the Urdu translation for the reading content."),
    )
    content_translation_urdu_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Content Translation in Urdu"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    content_translation_hindi = models.TextField(
        verbose_name=_("Content Translation in Hindi"),
        null=True,
        blank=True,
        help_text=_("Write the Hindi translation for the reading content."),
    )
    content_translation_hindi_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Content Translation in Hindi"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    explanation_of_content_urdu = models.TextField(
        verbose_name=_("Explanation of Content in Urdu"),
        null=True,
        blank=True,
        help_text=_("Write the explanation of the content in Urdu."),
    )
    explanation_of_content_urdu_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Explanation of Content in Urdu"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    explanation_of_content_hindi = models.TextField(
        verbose_name=_("Explanation of Content in Hindi"),
        null=True,
        blank=True,
        help_text=_("Write the explanation of the content in Hindi."),
    )
    explanation_of_content_hindi_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Explanation of Content in Hindi"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )

    # ========== Activity Flow: Quiz & Coloring Status Fields ==========
    QUIZ_STATUS_CHOICES = [
        ("quiz_locked", _("Quiz Locked")),
        ("quiz_unlocked", _("Quiz Unlocked")),
        ("quiz_submitted", _("Quiz Submitted")),
    ]
    
    COLORING_STATUS_CHOICES = [
        ("coloring_locked", _("Coloring Locked")),
        ("coloring_unlocked", _("Coloring Unlocked")),
        ("coloring_submitted", _("Coloring Submitted")),
    ]
    
    quiz_status = models.CharField(
        verbose_name=_("Quiz Status"),
        max_length=20,
        choices=QUIZ_STATUS_CHOICES,
        default="quiz_locked",
        db_index=True,
        help_text=_("Current status of the quiz: locked, unlocked, or submitted"),
    )
    
    coloring_status = models.CharField(
        verbose_name=_("Coloring Status"),
        max_length=20,
        choices=COLORING_STATUS_CHOICES,
        default="coloring_locked",
        db_index=True,
        help_text=_("Current status of the coloring activity: locked, unlocked, or submitted"),
    )
    coloring_image_url = models.FileField(
        verbose_name=_("Coloring Template Image"),
        upload_to="reading_content/coloring_templates/",
        blank=True,
        null=True,
        help_text=_("Blank PNG template image for student to color"),
    )
    submitted_coloring_image_url = models.FileField(
        verbose_name=_("Submitted Coloring Image"),
        upload_to="reading_content/submitted_coloring/",
        blank=True,
        null=True,
        help_text=_("Student's colored PNG artwork"),
    )

    """
    def expert_audio_player(self):
        return mark_safe(
            f"<audio controls><source src='{self.expert_audio.url}' type='audio/mpeg'></audio>"
        )
    """

    def __str__(self):
        return self.content

    class Meta:
        verbose_name = _("Reading Content")
        verbose_name_plural = _("Reading Contents")
        ordering = ["sub_chapter_number", "sequence_number"]


PART_OF_SPEECH_CHOICES = (
    # Core grammatical categories
    ("noun1", "Noun 1"),
    ("noun2", "Noun 2"),
    ("noun3", "Noun 3"),
    ("pronoun", "Pronoun"),
    ("verb1", "Verb 1"),
    ("verb2", "Verb 2"),
    ("verb3", "Verb 3"),
    ("adjective", "Adjective"),
    ("compound_adjective", "Compound Adjective"),
    ("adverb", "Adverb"),
    ("preposition", "Preposition"),
    ("conjunction", "Conjunction"),
    ("interjection", "Interjection"),
    ("article", "Article"),
    ("determiner", "Determiner"),
    ("letter", "Letter"),
    # Variants / forms
    ("phrasal_verb", "Phrasal Verb"),
    ("phrase", "Phrase"),
    ("sentence", "Sentence"),
    ("abbreviation", "Abbreviation"),
    ("acronym", "Acronym"),
    ("ordinal_number", "Ordinal Number"),
    ("cardinal_number", "Cardinal Number"),
    ("time", "Time"),
    # Figures of speech / stylistic devices
    ("simile", "Simile"),
    ("metaphor", "Metaphor"),
    ("personification", "Personification"),
    ("hyperbole", "Hyperbole"),
    ("euphemism", "Euphemism"),
    ("oxymoron", "Oxymoron"),
    ("pun", "Pun"),
    ("irony", "Irony"),
    ("expression", "Expression"),
    ("idiom", "Idiom"),
    ("onomatopoeia", "Onomatopoeia"),
    # Other / custom categories
    ("general", "General"),
    ("contraction", "Contraction"),
    ("direction", "Direction"),
    ("imperative", "Imperative"),
    ("clause", "Clause"),
    ("rhetorical_question", "Rhetorical Question"),
    ("question", "Question"),
    ("exclamation", "Exclamation"),
    ("proverb", "Proverb"),
    ("hetero1", "hetero 1"),
    ("hetero2", "hetero 2"),
    ("slogan", "Slogan"),
    ("title", "Title"),
    ("french", "French"),
    ("other_language", "Other Language"),
    ("blank", "Blank"),
    ("others", "Others"),
)


class WordContent(TimeStampedModel):
    word = models.CharField(verbose_name=_("Word"), max_length=50)
    part_of_speech = models.CharField(
        verbose_name=_("Part Of Speech"), max_length=20, choices=PART_OF_SPEECH_CHOICES
    )
    # meaning = models.CharField(
    #     verbose_name=_("Meaning"), max_length=500, blank=True, null=True
    # )
    pronunciation = models.TextField(
        verbose_name=_("Pronunciation"), blank=True, null=True
    )
    standard = models.CharField(
        verbose_name=_("Standard"), max_length=2, blank=True, null=True
    )
    # Commented `expert_audio` field
    """
    expert_audio = models.FileField(
        verbose_name=_("Expert Audio"),
        upload_to="word_content/expert_audio/",
        validators=[
            FileExtensionValidator(allowed_extensions=settings.ALLOWED_AUDIO_EXTENSIONS)
        ],
    )
    """
    # Commented `expert_name` field
    """
    expert_name = models.CharField(
        verbose_name=_("Expert Name"), max_length=50, default="Neerja"
    )
    """
    """
    def expert_audio_player(self):
        return mark_safe(
            f"<audio controls><source src='{self.expert_audio.url}' type='audio/mpeg'></audio>"
        )
    """

    def __str__(self):
        return f"{self.word} - {self.part_of_speech}"

    class Meta:
        verbose_name = _("Word Content")
        verbose_name_plural = _("Word Contents")
        unique_together = ("word", "part_of_speech")


class ReadingContentWordsMapping(models.Model):
    reading_content = models.ForeignKey(
        ReadingContent,
        on_delete=models.PROTECT,
        related_name="word_content_for_reading_contents",
        verbose_name=_("Reading Content"),
    )
    word_content = models.ForeignKey(
        WordContent,
        on_delete=models.PROTECT,
        related_name="reading_content_for_words",
        verbose_name=_("Word Content"),
    )
    index = models.IntegerField(verbose_name=_("Index Of Word in Reading Content"))

    def __str__(self):
        return (
            f"{self.reading_content.id} - {self.word_content} - "
            f"{self.word_content.part_of_speech} - {self.index}"
        )

    class Meta:
        verbose_name = _("Reading Content Word Mapping")
        verbose_name_plural = _("Reading Content Word Mappings")
        unique_together = ("reading_content", "index")
        ordering = (
            "reading_content",
            "index",
        )


class StudentReadingContentMap(ActivatorModel, TimeStampedModel):
    assignment = models.ForeignKey(
        Assignment,
        on_delete=models.PROTECT,
        related_name="student_wise_reading_contents",
    )
    student = models.ForeignKey(
        "users.Student",
        on_delete=models.PROTECT,
        related_name="assignment_wise_reading_contents",
        verbose_name=_("Student"),
    )
    reading_content = models.ForeignKey(
        ReadingContent,
        on_delete=models.PROTECT,
        related_name="reading_content_for_assignments_or_students",
    )
    saw = models.BooleanField(verbose_name=_("Saw by Student?"), default=False)

    @property
    def student_username(self):
        return self.student.user.username

    class Meta:
        verbose_name = _("Student Reading Content Mapping")
        verbose_name_plural = _("Student Reading Content Mappings")
        unique_together = ("assignment", "student", "reading_content")


class SubmittedRecordings(TimeStampedModel):
    assignment = models.ForeignKey(
        Assignment,
        on_delete=models.PROTECT,
        related_name="assignment_submitted_recordings",
        verbose_name=_("Assignment"),
    )
    reading_content = models.ForeignKey(
        ReadingContent,
        on_delete=models.PROTECT,
        related_name="submitted_recordings",
        verbose_name=_("Reading Content"),
    )
    student = models.ForeignKey(
        "users.Student",
        on_delete=models.PROTECT,
        related_name="students_submitted_recordings",
        verbose_name=_("Student"),
    )
    recording = models.FileField(
        verbose_name=_("Recording"),
        upload_to="reading_content/submitted_recordings/",
        validators=[
            FileExtensionValidator(allowed_extensions=settings.ALLOWED_AUDIO_EXTENSIONS)
        ],
    )
    is_submitted = models.BooleanField(verbose_name=_("Submitted?"), default=False)
    listened_to_expert = models.BooleanField(
        verbose_name=_("Listened to Expert"), default=False, max_length=5
    )
    misspelled_words = models.ManyToManyField(
        ReadingContentWordsMapping,
        related_name="submitted_recordings_for_words",
        verbose_name=_("Misspelled Words"),
        blank=True,
    )
    wpm = models.FloatField(verbose_name=_("Word Per Minute"), default=0)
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

    audio_duration = models.FloatField(
        null=True, blank=True
    )  # duration in seconds (optional)

    def recording_player(self):
        return mark_safe(
            f"<audio controls><source src='{self.recording.url}' type='audio/mpeg'></audio>"
        )

    @property
    def mistaken_words(self):
        return list(self.misspelled_words.values_list("word_content__word", flat=True))

    @property
    def student_username(self):
        return self.student.user.username

    def __str__(self):
        return self.reading_content.title

    @property
    def content(self):
        return self.reading_content.content

    class Meta:
        verbose_name = _("Reading Content Submission")
        verbose_name_plural = _("Reading Contents Submissions")


# Created new models namely 'Expert`, `ReadingContentAudios`, `WordContentAudios`
class Expert(TimeStampedModel):
    expert_name = models.CharField(
        verbose_name=_("Expert Name"), max_length=100, unique=True
    )
    expert_details = models.CharField(
        verbose_name=_("Expert Details"), max_length=150, blank=True, null=True
    )

    def __str__(self):
        return self.expert_name

    class Meta:
        verbose_name = _("Expert")
        verbose_name_plural = _("Experts")


class ReadingContentAudios(TimeStampedModel):
    reading_content = models.ForeignKey(
        "ReadingContent",
        on_delete=models.CASCADE,
        related_name="expert_audios",
        verbose_name=_("Reading Content"),
    )
    expert = models.ForeignKey(
        Expert,
        on_delete=models.CASCADE,
        related_name="reading_content_audios",
        verbose_name=_("Expert"),
    )
    expert_audio = models.FileField(
        verbose_name=_("Expert Audio"),
        upload_to="reading_content/expert_audio/",
        validators=[
            FileExtensionValidator(allowed_extensions=settings.ALLOWED_AUDIO_EXTENSIONS)
        ],
    )
    default = models.BooleanField(verbose_name=_("Default Audio"), default=True)
    timed_transcript = models.JSONField(null=True, blank=True)

    def expert_audio_player(self):
        return mark_safe(
            f"<audio controls><source src='{self.expert_audio.url}' type='audio/mpeg'></audio>"
        )

    def __str__(self):
        return f"{self.reading_content.title} - {self.expert.expert_name}"

    class Meta:
        verbose_name = _("Reading Content Audio")
        verbose_name_plural = _("Reading Content Audios")
        unique_together = ("reading_content", "expert")


class WordContentAudios(TimeStampedModel):
    word_content = models.ForeignKey(
        "WordContent",
        on_delete=models.CASCADE,
        related_name="expert_audios",
        verbose_name=_("Word Content"),
    )
    expert = models.ForeignKey(
        Expert,
        on_delete=models.CASCADE,
        related_name="word_content_audios",
        verbose_name=_("Expert"),
    )
    expert_audio = models.FileField(
        verbose_name=_("Expert Audio"),
        upload_to="word_content/expert_audio/",
        validators=[
            FileExtensionValidator(allowed_extensions=settings.ALLOWED_AUDIO_EXTENSIONS)
        ],
    )
    default = models.BooleanField(verbose_name=_("Default Audio"), default=True)
    loudness = models.FloatField(
        verbose_name=_("Loudness (LUFS)"),
        null=True,
        blank=True,
        help_text=_("Measured loudness in LUFS (lower = louder).")
    )

    def expert_audio_player(self):
        return mark_safe(
            f"<audio controls><source src='{self.expert_audio.url}' type='audio/mpeg'></audio>"
        )

    def __str__(self):
        return f"{self.word_content.word} - {self.expert.expert_name}"

    class Meta:
        verbose_name = _("Word Content Audio")
        verbose_name_plural = _("Word Content Audios")
        unique_together = ("word_content", "expert")


class ReadingContentImages(TimeStampedModel):
    reading_content = models.ForeignKey(
        "ReadingContent",
        on_delete=models.CASCADE,
        related_name="content_images",
        verbose_name=_("Reading Content"),
    )
    word_index = models.IntegerField(
        verbose_name=_("Word Index"),
        default=0,
        help_text=_("Index after which the image should appear"),
    )
    high_resolution = models.ImageField(
        verbose_name=_("High Resolution Image"),
        upload_to="reading_content/images/high_res/",
        help_text=_("High resolution image (required)"),
    )
    medium_resolution = models.ImageField(
        verbose_name=_("Medium Resolution Image"),
        upload_to="reading_content/images/medium_res/",
        blank=True,
        null=True,
        help_text=_("Medium resolution image (optional)"),
    )
    low_resolution = models.ImageField(
        verbose_name=_("Low Resolution Image"),
        upload_to="reading_content/images/low_res/",
        blank=True,
        null=True,
        help_text=_("Low resolution image (optional)"),
    )

    def high_res_preview(self):
        if self.high_resolution:
            return mark_safe(f'<img src="{self.high_resolution.url}" width="150" />')
        return ""

    def medium_res_preview(self):
        if self.medium_resolution:
            return mark_safe(f'<img src="{self.medium_resolution.url}" width="100" />')
        return ""

    def low_res_preview(self):
        if self.low_resolution:
            return mark_safe(f'<img src="{self.low_resolution.url}" width="50" />')
        return ""

    class Meta:
        verbose_name = _("Reading Content Image")
        verbose_name_plural = _("Reading Content Images")
        ordering = ["word_index"]
        unique_together = ("reading_content", "word_index")

    def __str__(self):
        return f"Image at word index {self.word_index} for {self.reading_content.title}"


class WordContentVoicemakerAudios(models.Model):
    ENGINE_CHOICES = [
        ("standard", "Standard"),
        ("neural", "Neural"),
        ("turbo", "Turbo"),
        ("highres", "High Res"),
    ]

    VOICE_ID_CHOICES = [
        ("proplus-Aditi", "Aditi - Warm and Friendly Animated Storytelling"),
        ("proplus-Neerja", "Neerja - Most Recognized Voice"),
        ("proplus-PriyaSharma", "Priya - Calm and gentle Storytelling"),
        ("proplus-Anaya", "Anaya - Casual yet emotionally versatile for everyday use"),
        (
            "proplus-Akanksha",
            "Akanksha - Clear and captivating for continuous listening",
        ),
    ]

    LANGUAGE_CODE_CHOICES = [
        ("en-US", "American English"),
        ("en-IN", "Indian English"),
        ("en-GB", "British English"),
    ]

    OUTPUT_FORMAT_CHOICES = [
        ("mp3", "MP3"),
        ("wav", "WAV"),
    ]

    SAMPLE_RATE_CHOICES = [
        ("48000", "48000"),
        ("44100", "44100"),
        ("24000", "24000"),
        ("22050", "22050"),
        ("16000", "16000"),
        ("8000", "8000"),
    ]

    MASTER_SETTINGS_CHOICES = [
        ("advanced_v1", "Advanced V1"),
        ("advanced_v2", "Advanced V2"),
    ]

    word = models.CharField(verbose_name=_("Word"), max_length=100, unique=True)
    path = models.URLField(verbose_name=_("Audio Path"), max_length=500)
    engine = models.CharField(
        verbose_name=_("Engine"),
        max_length=20,
        choices=ENGINE_CHOICES,
        default="neural",
    )
    voice_id = models.CharField(
        verbose_name=_("Voice ID"),
        max_length=50,
        choices=VOICE_ID_CHOICES,
        default="proplus-PriyaSharma",
    )
    language_code = models.CharField(
        verbose_name=_("Language Code"),
        max_length=10,
        choices=LANGUAGE_CODE_CHOICES,
        default="en-IN",
    )
    accent_code = models.CharField(
        verbose_name=_("Accent Code"),
        max_length=10,
        choices=LANGUAGE_CODE_CHOICES,  # Using same choices as language_code
        default="en-IN",
    )
    output_format = models.CharField(
        verbose_name=_("Output Format"),
        max_length=5,
        choices=OUTPUT_FORMAT_CHOICES,
        default="mp3",
    )
    sample_rate = models.CharField(
        verbose_name=_("Sample Rate"),
        max_length=10,
        choices=SAMPLE_RATE_CHOICES,
        default="48000",
    )
    master_settings = models.CharField(
        verbose_name=_("Master Settings"),
        max_length=20,
        choices=MASTER_SETTINGS_CHOICES,
        default="advanced_v1",
    )
    master_volume = models.IntegerField(
        verbose_name=_("Master Volume"),
        validators=[MinValueValidator(-20), MaxValueValidator(20)],
        default=0,
        help_text=_("Enter a value between -20 and 20"),
    )
    master_speed = models.IntegerField(
        verbose_name=_("Master Speed"),
        validators=[MinValueValidator(-100), MaxValueValidator(100)],
        default=-50,
        help_text=_("Enter a value between -100 and 100"),
    )
    master_pitch = models.IntegerField(
        verbose_name=_("Master Pitch"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        default=0,
        help_text=_("Enter a value between 0 and 100"),
    )
    created = models.DateTimeField(verbose_name=_("Created Date"), auto_now_add=True)
    modified = models.DateTimeField(verbose_name=_("Modified Date"), auto_now=True)

    def audio_player(self):
        if self.path:
            return mark_safe(
                f'<audio controls><source src="{self.path}" type="audio/{self.output_format}"></audio>'
            )
        return ""

    audio_player.short_description = "Audio Preview"

    def __str__(self):
        return self.word

    class Meta:
        verbose_name = _("Word Content Voicemaker Audio")
        verbose_name_plural = _("Word Content Voicemaker Audios")


class QuizQuestion(TimeStampedModel):
    QUESTION_TYPES = [
        ("comprehension", _("Comprehension")),
        ("vocabulary", _("Vocabulary")),
        ("inference", _("Inference")),
        ("grammar", _("Grammar")),
        ("best_title", _("Best Title")),
    ]
    
    reading_content = models.ForeignKey(
        "ReadingContent",
        on_delete=models.CASCADE,
        related_name="quizzes",
        verbose_name=_("Reading Content"),
    )
    question_number = models.PositiveIntegerField(
        verbose_name=_("Question Number"),
        default=1,
        help_text=_("Sequential number of the question (1, 2, 3, etc.)"),
    )
    question_type = models.CharField(
        verbose_name=_("Question Type"),
        max_length=20,
        choices=QUESTION_TYPES,
        default="comprehension",
        help_text=_("Category of the question"),
    )
    question_subtype = models.CharField(
        max_length=250,
        verbose_name=_("Question Subtype"),
        blank=True,
        null=True,
        help_text=_("Enter a custom subtype (e.g., 'Grammar - Past Tense', 'Vocabulary - Synonyms')"),
    )
    text = models.TextField(
        verbose_name=_("Question Text"), 
        help_text=_("Enter the question text (e.g., 'What is the past tense of \"go\"?')"),
    )
    image = models.ImageField(
        verbose_name=_("Question Image"),
        upload_to="quiz_questions/images/%Y/%m/%d/",
        blank=True,
        null=True,
        help_text=_("Optional image to display below the question text"),
    )
    hint = models.TextField(
        verbose_name=_("Hint"),
        blank=True,
        null=True,
        help_text=_("Helpful hint for students (e.g., 'Think about a word that starts with \"w\". \"Go\" is an irregular verb.')"),
    )
    tip_text = models.TextField(
        verbose_name=_("Tip Text"),
        blank=True,
        null=True,
        help_text=_("Additional tip or guidance text for students"),
    )
    tip_image = models.ImageField(
        verbose_name=_("Tip Image"),
        upload_to="quiz_questions/tips/%Y/%m/%d/",
        blank=True,
        null=True,
        help_text=_("Optional image to accompany the tip"),
    )
    explanations = models.JSONField(
        verbose_name=_("Explanations"),
        default=list,
        blank=True,
        help_text=_("Array of explanations (one per option). Maps 1:1 with options. Format: [\"Incorrect explanation for option 1\", \"Correct explanation for option 2\", ...]"),
    )

    class Meta:
        verbose_name = _("Quiz Question")
        verbose_name_plural = _("Quiz Questions")
        ordering = ["reading_content", "question_number"]
        unique_together = ["reading_content", "question_number"]

    def _normalize_choice(self, value, choices):
        """
        Convert display name to code if needed.
        Accepts both code format (comprehension, vocabulary) and display name format (Comprehension, Vocabulary).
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
        """Normalize choice formats to accept both code and display name."""
        # Normalize question_type to accept both code and display name
        self.question_type = self._normalize_choice(self.question_type, self.QUESTION_TYPES)
        
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Q{self.question_number}: {self.text[:30]}"


class QuizQuestionOption(TimeStampedModel):
    question = models.ForeignKey(
        QuizQuestion,
        on_delete=models.CASCADE,
        related_name="options",
        verbose_name=_("Quiz Question"),
    )
    option_index = models.PositiveIntegerField(
        verbose_name=_("Option Index"),
        default=0,
        help_text=_("Position of this option (0-based: 0, 1, 2, 3, etc.)"),
    )
    text = models.TextField(
        verbose_name=_("Option Text"), 
        help_text=_("Enter the option text"),
    )
    is_correct = models.BooleanField(
        verbose_name=_("Is Correct Answer"), 
        default=False,
    )
    explanation = models.TextField(
        verbose_name=_("Option Explanation"),
        blank=True,
        null=True,
        help_text=_("Explanation for this option (shown after student selects it)"),
    )
    image = models.ImageField(
        verbose_name=_("Option Image"),
        upload_to="quiz_option_images/%Y/%m/%d/",
        blank=True,
        null=True,
        help_text=_("Optional image to display with this option"),
    )

    class Meta:
        verbose_name = _("Quiz Question Option")
        verbose_name_plural = _("Quiz Question Options")
        ordering = ["question", "option_index"]
        unique_together = ["question", "option_index"]

    def __str__(self):
        return f"Q{self.question.question_number} - Option {self.option_index}: {self.text[:40]}"


class StudentQuizMap(TimeStampedModel):
    student = models.ForeignKey(
        "users.Student", on_delete=models.CASCADE, related_name="quiz_mappings"
    )
    quiz_question = models.ForeignKey(
        QuizQuestion, on_delete=models.CASCADE, related_name="student_mappings"
    )
    assignment = models.ForeignKey(
        "Assignment", on_delete=models.CASCADE, related_name="quiz_mappings"
    )
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ["student", "quiz_question", "assignment"]

    def save(self, *args, **kwargs):
        if self.completed and self.completed_at is None:
            self.completed_at = timezone.now()
        super().save(*args, **kwargs)


class StudentQuizResponse(TimeStampedModel):
    student_quiz = models.ForeignKey(
        StudentQuizMap, on_delete=models.CASCADE, related_name="responses"
    )
    question = models.ForeignKey(
        QuizQuestion, on_delete=models.CASCADE, related_name="student_responses"
    )
    selected_option = models.ForeignKey(
        QuizQuestionOption, on_delete=models.CASCADE, related_name="responses"
    )
    is_correct = models.BooleanField(default=False)
    response_time = models.DurationField(null=True, blank=True)

    class Meta:
        unique_together = ["student_quiz", "question"]


class QuizSubmission(TimeStampedModel):
    """
    Tracks complete quiz submissions from students including score, attempts, and attempt details.
    
    One submission per student per reading_content per assignment.
    Stores the overall score and detailed per-question performance data.
    """
    student = models.ForeignKey(
        "users.Student",
        on_delete=models.CASCADE,
        related_name="quiz_submissions",
        verbose_name=_("Student"),
    )
    reading_content = models.ForeignKey(
        "ReadingContent",
        on_delete=models.CASCADE,
        related_name="quiz_submissions",
        verbose_name=_("Reading Content"),
    )
    assignment = models.ForeignKey(
        "Assignment",
        on_delete=models.CASCADE,
        related_name="quiz_submissions",
        verbose_name=_("Assignment"),
    )
    score_percent = models.FloatField(
        verbose_name=_("Score Percentage"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text=_("Final score as percentage (0-100)"),
    )
    submission_data = models.JSONField(
        verbose_name=_("Submission Data"),
        default=dict,
        help_text=_("Complete submission payload with question details and responses"),
    )
    submitted_at = models.DateTimeField(
        verbose_name=_("Submitted At"),
        auto_now_add=True,
    )

    class Meta:
        verbose_name = _("Quiz Submission")
        verbose_name_plural = _("Quiz Submissions")
        unique_together = ["student", "reading_content", "assignment"]
        ordering = ["-submitted_at"]
        indexes = [
            models.Index(fields=["student", "reading_content"]),
            models.Index(fields=["assignment", "submitted_at"]),
        ]

    def __str__(self):
        return f"{self.student.user.username} - {self.reading_content.title} ({self.score_percent}%)"


class ColoringSubmission(TimeStampedModel):
    """
    Tracks colored artwork submissions from students.
    
    Stores the student's completed coloring artwork as PNG file.
    One submission per student per reading_content per assignment.
    """
    student = models.ForeignKey(
        "users.Student",
        on_delete=models.CASCADE,
        related_name="coloring_submissions",
        verbose_name=_("Student"),
    )
    reading_content = models.ForeignKey(
        "ReadingContent",
        on_delete=models.CASCADE,
        related_name="coloring_submissions",
        verbose_name=_("Reading Content"),
    )
    assignment = models.ForeignKey(
        "Assignment",
        on_delete=models.CASCADE,
        related_name="coloring_submissions",
        verbose_name=_("Assignment"),
    )
    colored_image = models.FileField(
        verbose_name=_("Colored Image"),
        upload_to="student_submissions/coloring/%Y/%m/%d/",
        validators=[FileExtensionValidator(allowed_extensions=["png", "jpg", "jpeg"])],
        help_text=_("Student's colored PNG artwork"),
    )
    submitted_at = models.DateTimeField(
        verbose_name=_("Submitted At"),
        auto_now_add=True,
    )

    class Meta:
        verbose_name = _("Coloring Submission")
        verbose_name_plural = _("Coloring Submissions")
        unique_together = ["student", "reading_content", "assignment"]


class UserReadingProgress(TimeStampedModel):
    """
    Per-user tracking of reading content progress including quiz and coloring statuses.
    
    This model separates user-specific progress from the master ReadingContent template.
    Each user gets their own status for quiz and coloring activities within a specific assignment,
    allowing different users to have different progress states independently.
    
    Instead of hardcoded status flow (locked → unlocked → submitted), this model allows:
    - Any status transition (flexibility for different pedagogical approaches)
    - Per-user state management (one student's progress doesn't affect others)
    - Admin defaults applied only on new assignments (not live data)
    
    Fields:
    - user: The student taking the assignment
    - assignment: The assignment containing this reading content
    - reading_content: The specific content being tracked
    - quiz_status: Current quiz status (unaffected by other students)
    - coloring_status: Current coloring status (unaffected by other students)
    - quiz_submitted_at: When quiz was completed (NULL if not submitted)
    - coloring_submitted_at: When coloring was completed (NULL if not submitted)
    - quiz_submission_data: JSON data from quiz submission (stored for easy retrieval)
    - coloring_submission_data: JSON data from coloring submission (stored for easy retrieval)
    """
    QUIZ_STATUS_CHOICES = [
        ("quiz_locked", _("Quiz Locked")),
        ("quiz_unlocked", _("Quiz Unlocked")),
        ("quiz_submitted", _("Quiz Submitted")),
    ]
    
    COLORING_STATUS_CHOICES = [
        ("coloring_locked", _("Coloring Locked")),
        ("coloring_unlocked", _("Coloring Unlocked")),
        ("coloring_submitted", _("Coloring Submitted")),
    ]
    
    user = models.ForeignKey(
        "users.Student",
        on_delete=models.CASCADE,
        related_name="reading_progress",
        verbose_name=_("Student"),
    )
    assignment = models.ForeignKey(
        "Assignment",
        on_delete=models.CASCADE,
        related_name="user_progress_records",
        verbose_name=_("Assignment"),
    )
    reading_content = models.ForeignKey(
        "ReadingContent",
        on_delete=models.CASCADE,
        related_name="user_progress_records",
        verbose_name=_("Reading Content"),
    )
    
    quiz_status = models.CharField(
        verbose_name=_("Quiz Status"),
        max_length=20,
        choices=QUIZ_STATUS_CHOICES,
        default="quiz_locked",
        db_index=True,
        help_text=_("Current quiz status: locked, unlocked, or submitted"),
    )
    coloring_status = models.CharField(
        verbose_name=_("Coloring Status"),
        max_length=20,
        choices=COLORING_STATUS_CHOICES,
        default="coloring_locked",
        db_index=True,
        help_text=_("Current coloring status: locked, unlocked, or submitted"),
    )
    
    quiz_submitted_at = models.DateTimeField(
        verbose_name=_("Quiz Submitted At"),
        null=True,
        blank=True,
        help_text=_("Timestamp when student submitted the quiz"),
    )
    coloring_submitted_at = models.DateTimeField(
        verbose_name=_("Coloring Submitted At"),
        null=True,
        blank=True,
        help_text=_("Timestamp when student submitted the coloring"),
    )
    
    quiz_submission_data = models.JSONField(
        verbose_name=_("Quiz Submission Data"),
        default=dict,
        blank=True,
        help_text=_("Complete quiz submission payload for quick access"),
    )
    coloring_submission_data = models.JSONField(
        verbose_name=_("Coloring Submission Data"),
        default=dict,
        blank=True,
        help_text=_("Complete coloring submission payload for quick access"),
    )

    class Meta:
        verbose_name = _("User Reading Progress")
        verbose_name_plural = _("User Reading Progress")
        unique_together = ["user", "assignment", "reading_content"]
        ordering = ["-created"]
        indexes = [
            models.Index(fields=["user", "assignment"]),
            models.Index(fields=["user", "reading_content"]),
            models.Index(fields=["quiz_status"]),
            models.Index(fields=["coloring_status"]),
        ]

    def __str__(self):
        return f"{self.user.user.username} - {self.reading_content.title} - {self.assignment.code}"


class QuestionAttempt(TimeStampedModel):
    """
    Tracks detailed attempt data for individual quiz questions.
    
    Stores performance metrics for each question including attempts, hints used,
    selected options (first and final), and score awarded.
    
    This granular tracking allows for detailed performance analysis per question.
    """
    submission = models.ForeignKey(
        QuizSubmission,
        on_delete=models.CASCADE,
        related_name="question_attempts",
        verbose_name=_("Quiz Submission"),
    )
    question = models.ForeignKey(
        QuizQuestion,
        on_delete=models.CASCADE,
        related_name="attempts",
        verbose_name=_("Quiz Question"),
    )
    attempts = models.PositiveIntegerField(
        verbose_name=_("Number of Attempts"),
        default=1,
        help_text=_("Number of times the student attempted this question"),
    )
    hint_used = models.BooleanField(
        verbose_name=_("Hint Used"),
        default=False,
        help_text=_("Whether the student used the hint for this question"),
    )
    first_selected_option = models.PositiveIntegerField(
        verbose_name=_("First Selected Option"),
        null=True,
        blank=True,
        help_text=_("Index of first option selected by student (0-based)"),
    )
    final_selected_option = models.PositiveIntegerField(
        verbose_name=_("Final Selected Option"),
        null=True,
        blank=True,
        help_text=_("Index of final option selected by student (0-based)"),
    )
    score_awarded = models.FloatField(
        verbose_name=_("Score Awarded"),
        default=0.0,
        validators=[MinValueValidator(0)],
        help_text=_("Score awarded for this question"),
    )

    class Meta:
        verbose_name = _("Question Attempt")
        verbose_name_plural = _("Question Attempts")
        unique_together = ["submission", "question"]
        ordering = ["question__question_number"]
        indexes = [
            models.Index(fields=["submission", "question"]),
            models.Index(fields=["submission"]),
        ]

    def __str__(self):
        return f"{self.submission.student.user.username} - Q{self.question.question_number} ({self.score_awarded} pts)"


class TrialRecordings(models.Model):
    uuid = models.UUIDField(default=uuid.uuid4, editable=False)
    recording_count = models.PositiveIntegerField(default=0)
    score = models.FloatField(null=True, blank=True)
    transcribed_text = models.TextField()
    misspelled_word_mappings = models.ManyToManyField(
        "ReadingContentWordsMapping", related_name="trial_attempts"
    )
    attempts = models.PositiveIntegerField(default=0)
    reading_content = models.ForeignKey(
        "ReadingContent", on_delete=models.SET_NULL, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"UUID: {self.uuid}, Score: {self.score}, Attempts: {self.attempts}"

    class Meta:
        verbose_name = _("Trail Recording")
        verbose_name_plural = _("Trail Recordings")


class Meaning(models.Model):
    word_phrase = models.CharField(max_length=255)
    type = models.CharField(
        max_length=20, choices=PART_OF_SPEECH_CHOICES, default="general"
    )
    generic_meaning = models.TextField(blank=True, null=True)
    root_word = models.CharField(max_length=255, blank=True, null=True)
    media = models.FileField(upload_to="meaning_media/", blank=True, null=True)
    example = models.TextField(blank=True, null=True)
    # Generic Meaning Translation fields
    generic_meaning_kannada = models.TextField(
        verbose_name=_("Generic Meaning (Kannada)"),
        blank=True,
        null=True,
        help_text=_("Kannada translation of the word generic meaning."),
    )
    generic_meaning_kannada_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Generic Meaning (Kannada)"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    generic_meaning_marathi = models.TextField(
        verbose_name=_("Generic Meaning (Marathi)"),
        blank=True,
        null=True,
        help_text=_("Marathi translation of the word generic meaning."),
    )
    generic_meaning_marathi_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Generic Meaning (Marathi)"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    generic_meaning_urdu = models.TextField(
        verbose_name=_("Generic Meaning (Urdu)"),
        blank=True,
        null=True,
        help_text=_("Urdu translation of the word generic meaning."),
    )
    generic_meaning_urdu_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Generic Meaning (Urdu)"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )
    generic_meaning_hindi = models.TextField(
        verbose_name=_("Generic Meaning (Hindi)"),
        blank=True,
        null=True,
        help_text=_("Hindi translation of the word generic meaning."),
    )
    generic_meaning_hindi_linebreaks = models.CharField(
        verbose_name=_("Linebreaks for Generic Meaning (Hindi)"),
        max_length=255,
        help_text=_(
            "Comma-separated word counts at which to break lines (e.g., '5,10,12')"
        ),
        blank=True,
        null=True,
    )

    class Meta:
        unique_together = ("word_phrase", "type")

    def __str__(self):
        return f"{self.word_phrase} - {self.type}"


class ReadingContentMeaningMapping(models.Model):
    reading_content = models.ForeignKey(
        "ReadingContent", on_delete=models.CASCADE, related_name="meaning_mappings"
    )
    meaning = models.ForeignKey(
        Meaning, on_delete=models.CASCADE, related_name="reading_content_mappings"
    )
    passage_meaning = models.TextField(
        verbose_name=_("Passage Specific Meaning in English"),
        blank=True,
        null=True,
        help_text=_("Write the passage-specific meaning in English."),
    )
    passage_meaning_kannada = models.TextField(
        verbose_name=_("Passage Specific Meaning in Kannada"),
        blank=True,
        null=True,
        help_text=_("Kannada translation of passage meaning."),
    )
    passage_meaning_marathi = models.TextField(
        verbose_name=_("Passage Specific Meaning in Marathi"),
        blank=True,
        null=True,
        help_text=_("Marathi translation of passage meaning."),
    )
    passage_meaning_urdu = models.TextField(
        verbose_name=_("Passage Specific Meaning in Urdu"),
        blank=True,
        null=True,
        help_text=_("Urdu translation of passage meaning."),
    )
    passage_meaning_hindi = models.TextField(
        verbose_name=_("Passage Specific Meaning in Hindi"),
        blank=True,
        null=True,
        help_text=_("Hindi translation of passage meaning."),
    )
    index = models.PositiveIntegerField(null=True)

    class Meta:
        unique_together = ("reading_content", "meaning")

    def __str__(self):
        return f"{self.meaning.word_phrase} in {self.reading_content.title}"





class PartsOfSpeechDetail(TimeStampedModel):

    PART_OF_SPEECH_TYPE_CHOICES = PART_OF_SPEECH_CHOICES
    
    part_of_speech_type = models.CharField(
        verbose_name=_("Part of Speech Type"),
        max_length=20,
        choices=PART_OF_SPEECH_TYPE_CHOICES,
        unique=True,
        help_text=_("The grammatical category (e.g., noun, verb, adjective)."),
    )
    
    definition = models.TextField(
        verbose_name=_("Definition"),
        help_text=_("Clear and concise definition of this part of speech."),
    )
    
    usage = models.TextField(
        verbose_name=_("Usage"),
        blank=True,
        null=True,
        help_text=_("How and when this part of speech is used in sentences."),
    )
    
    examples = models.TextField(
        verbose_name=_("Examples"),
        blank=True,
        null=True,
        help_text=_("Practical examples demonstrating this part of speech."),
    )
    
    easy_trick = models.TextField(
        verbose_name=_("Easy Trick"),
        blank=True,
        null=True,
        help_text=_("Memory tricks or mnemonics to remember this part of speech."),
    )
    
    media = models.FileField(
        verbose_name=_("Media"),
        upload_to="parts_of_speech_media/",
        blank=True,
        null=True,
        help_text=_("Audio, video, or image file for better understanding."),
    )
    
    is_active = models.BooleanField(
        verbose_name=_("Is Active"),
        default=True,
        help_text=_("Whether this part of speech is available for users."),
    )
    
    class Meta:
        verbose_name = _("Part of Speech Detail")
        verbose_name_plural = _("Parts of Speech Details")
        ordering = ["part_of_speech_type"]
        indexes = [
            models.Index(fields=["part_of_speech_type"]),
            models.Index(fields=["is_active"]),
        ]
    
    def __str__(self):
        return self.get_part_of_speech_type_display()

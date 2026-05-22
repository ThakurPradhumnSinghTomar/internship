from django import forms
from django.contrib import admin, messages
from django.contrib.admin import ModelAdmin, TabularInline
from django.db.models import Prefetch, TextField
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from nested_admin import NestedStackedInline, NestedTabularInline, NestedModelAdmin

from praccel.assignment.models import ReadingContent
from praccel.school.models import (
    School,
    SchoolBranch,
    Section,
    SectionTextbookPreference,
    Standard,
    StudentTextbookPreference,
    SubstituteTeacher,
    Textbook,
    TextbookChapter,
    ChapterHeading,
    ChapterSubheading,
    Question,
    Option,
    MatchLeft,
    MatchRight,
    MatchAnswer,
    QuestionAnswerImage,
    QuestionAnswerVideo,
    QuestionImage,
    GridRow,
    GridCell,
    ColoringQuestion,
    SubQuestion,
)


class CompactTextFieldMixin:
    """Mixin to minimize textarea heights for TextFields"""
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if isinstance(db_field, TextField):
            kwargs['widget'] = forms.Textarea(attrs={'rows': 3, 'cols': 80})
        return super().formfield_for_dbfield(db_field, request, **kwargs)


# Inlines
class SchoolBranchInline(TabularInline):
    model = SchoolBranch
    fk_name = "school"
    extra = 1
    show_change_link = True
    search_fields = ["name", "school__name"]


class SectionInline(TabularInline):
    model = Section
    extra = 1
    show_change_link = True
    search_fields = ["school_branch__name", "standard__name", "name"]


class SubstituteTeacherInline(TabularInline):
    model = SubstituteTeacher
    extra = 1
    autocomplete_fields = ["teacher"]


# School Admin
@admin.register(School)
class SchoolAdmin(ModelAdmin):
    list_display = ["name"]
    search_fields = ["name"]
    inlines = [SchoolBranchInline]


@admin.register(StudentTextbookPreference)
class StudentTextbookPreferenceAdmin(ModelAdmin):
    search_fields = ["student__user_name"]


# SchoolBranch Admin
@admin.register(SchoolBranch)
class SchoolBranchAdmin(ModelAdmin):
    list_display = ["school", "name", "syllabus", "country", "state", "city", "use_credit"]
    search_fields = ["name"]
    inlines = [SectionInline]


# Standard Admin
@admin.register(Standard)
class StandardAdmin(ModelAdmin):
    list_display = ["name", "academic_year"]
    search_fields = ["name"]
    inlines = [SectionInline]


class SectionTextbookPreferenceInline(admin.TabularInline):
    model = SectionTextbookPreference
    extra = 1
    autocomplete_fields = ["textbook"]
    fields = ["textbook", "assignment_default", "classroom_default"]
    verbose_name = "Textbook preference for assigning passage"
    verbose_name_plural = "Textbook preferences for assigning passage"


@admin.register(Section)
class SectionAdmin(ModelAdmin):
    list_display = [
        "school_branch",
        "standard",
        "name",
        "get_textbooks",
        "show_textbook",
        "language_priority",
        "expert",
    ]
    search_fields = ["school_branch__name"]
    inlines = [SubstituteTeacherInline, SectionTextbookPreferenceInline]
    list_editable = ["show_textbook"]
    autocomplete_fields = ["school_branch"]

    def get_textbooks(self, obj):
        return ", ".join([t.name for t in obj.textbook.all()])

    get_textbooks.short_description = "Textbooks"


# Textbook Admin (⬅ removed the inline)
@admin.register(Textbook)
class TextbookAdmin(ModelAdmin):
    list_display = ["display_name", "name", "standard"]
    search_fields = ["name", "display_name"]
    list_filter = ["name", "standard"]


# Admin Action for Unlinking
@admin.action(description="Unlink reading contents")
def unlink_and_delete_chapters(modeladmin, request, queryset):
    for chapter in queryset:
        ReadingContent.objects.filter(textbook_chapter=chapter).update(
            textbook_chapter=None
        )
    messages.success(request, "Selected chapters unlinked successfully.")


# ============================================================================
# TEXTBOOK Q&A SYSTEM INLINES (2-Level Nesting)
# ============================================================================
# ChapterHeadingInline: Shown in TextbookChapterAdmin
# ChapterSubheadingInline: Shown in ChapterHeadingAdmin
# All question inlines: Shown only in QuestionAdmin (not nested deeper)


class ChapterHeadingInline(admin.TabularInline):
    """
    Inline for managing headings within a chapter.
    Shows all headings for a chapter on one page with "Add Heading" button.
    """
    model = ChapterHeading
    extra = 1  # One empty form for adding new heading
    max_num = 100  # Reasonable limit for headings per chapter
    fields = ("order", "title")
    ordering = ["order"]
    show_change_link = True  # Link to full heading form if needed

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'chapter_id', 'order', 'title', 'created_at'
        )


class ChapterSubheadingInline(admin.TabularInline):
    """
    Inline for managing subheadings within a heading.
    Shows all subheadings for a heading on one page with "Add Subheading" button.
    """
    model = ChapterSubheading
    extra = 1  # One empty form for adding new subheading
    max_num = 100  # Reasonable limit for subheadings per heading
    fields = ("order", "title", "image", "is_active")
    ordering = ["order"]
    show_change_link = True  # Link to full subheading form if needed

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'heading_id', 'chapter_id', 'order', 'title', 'image', 'is_active', 'created_at'
        )


class QuestionInline(admin.TabularInline):
    """
    Inline for managing questions within a subheading.
    Shows basic question info with link to full editor.
    """
    model = Question
    extra = 0
    max_num = 100  # Reasonable limit to prevent excessive loading
    fields = ("question_number", "question_type", "short_text")
    ordering = ["question_number"]
    show_change_link = True  # Open full question editor
    readonly_fields = ("short_text",)

    def get_queryset(self, request):
        """Optimize: Load only necessary fields and select related subheading."""
        return super().get_queryset(request).select_related('subheading').only(
            'id', 'subheading_id', 'question_number', 'question_type',
            'subheading__id', 'subheading__title'
        )

    def short_text(self, obj):
        """Display subheading name for better question identification."""
        return obj.subheading.title if obj.subheading else "N/A"
    short_text.short_description = "Subheading"


class QuestionAnswerImageInline(NestedTabularInline):
    """Inline for multiple answer images - optimized queryset."""
    model = QuestionAnswerImage
    extra = 1  # One empty form for adding new answer image
    max_num = 10  # Limit images per question
    fields = ("order", "image", "alt_text")
    ordering = ["order"]
    classes = ['collapse']
    verbose_name_plural = "Answer Images"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'order', 'image', 'alt_text', 'created_at'
        )


class QuestionAnswerVideoInline(NestedTabularInline):
    """Inline for multiple answer videos - optimized queryset."""
    model = QuestionAnswerVideo
    extra = 1  # One empty form for adding new answer video
    max_num = 10  # Limit videos per question
    fields = ("order", "video", "video_type", "title", "description")
    ordering = ["order"]
    classes = ['collapse']
    verbose_name_plural = "Answer Videos"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'order', 'video', 'video_type', 'title', 'description', 'created_at'
        )


class QuestionImageInline(NestedTabularInline):
    """Inline for multiple question images - optimized queryset."""
    model = QuestionImage
    extra = 1  # One empty form for adding new image
    max_num = 10  # Limit images per question
    fields = ("order", "image", "alt_text")
    ordering = ["order"]
    classes = ['collapse']
    verbose_name_plural = "Question Images"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'order', 'image', 'alt_text', 'created_at'
        )


class OptionInline(CompactTextFieldMixin, NestedTabularInline):
    """Inline for MCQ and True/False options - optimized."""
    model = Option
    extra = 1  # One empty form for adding new option
    max_num = 6  # Limit to letter choices A-F
    fields = ("option_number", "option_text", "is_correct", "order")
    ordering = ["option_number"]
    classes = ['collapse']
    verbose_name_plural = "Options (MCQ / True-False)"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'option_number', 'option_text', 'is_correct', 'order', 'created_at'
        )


class MatchLeftInline(CompactTextFieldMixin, NestedTabularInline):
    """Left-column items for 'Match the Following' questions."""
    model = MatchLeft
    extra = 1  # One empty form for adding new left item
    max_num = 20  # Reasonable limit for match items
    fields = ("item_number", "item_text", "image", "order")
    ordering = ["item_number"]
    classes = ['collapse']
    verbose_name = "Left Item"
    verbose_name_plural = "Step 1: Left Column Items"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'item_number', 'item_text', 'image', 'order', 'created_at'
        )


class MatchRightInline(CompactTextFieldMixin, NestedTabularInline):
    """Right-column items for 'Match the Following' questions."""
    model = MatchRight
    extra = 1  # One empty form for adding new right item
    max_num = 20  # Reasonable limit for match items
    fields = ("item_number", "item_text", "image", "order")
    ordering = ["item_number"]
    classes = ['collapse']
    verbose_name = "Right Item"
    verbose_name_plural = "Step 2: Right Column Items"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'item_number', 'item_text', 'image', 'order', 'created_at'
        )


class MatchAnswerInline(NestedTabularInline):
    """Correct pairs for 'Match the Following' questions - optimized."""
    model = MatchAnswer
    extra = 1  # One empty form for adding new pair
    max_num = 20  # Limit match pairs
    fields = ("pair_number", "left_item", "right_item", "image")
    ordering = ["pair_number"]
    classes = ['collapse']
    verbose_name = "Pair"
    verbose_name_plural = "Step 3: Correct Pairs (Save question first)"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'left_item_id', 'right_item_id', 'pair_number', 'image', 'created_at'
        )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """Filter left_item and right_item to only show items for the current question."""
        if db_field.name == 'left_item':
            # Get the parent question from the URL
            question_id = request.resolver_match.kwargs.get('object_id')
            if question_id:
                kwargs['queryset'] = MatchLeft.objects.filter(question_id=question_id)
        elif db_field.name == 'right_item':
            # Get the parent question from the URL
            question_id = request.resolver_match.kwargs.get('object_id')
            if question_id:
                kwargs['queryset'] = MatchRight.objects.filter(question_id=question_id)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class GridCellInline(CompactTextFieldMixin, NestedTabularInline):
    """Inline for grid cells with reveal options - nested in GridRowInline."""
    model = GridCell
    extra = 1  # One empty form for adding new cell
    max_num = 20  # Limit cells per row
    fields = (
        "column_number",
        "text",
        "image",
        "audio",
        "underline_text",
        "hidden_text",
        "reveal_underline",
        "reveal_circle",
    )
    ordering = ["column_number"]
    verbose_name = "Cell"
    verbose_name_plural = "Cells"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'row_id', 'column_number', 'text', 'image', 'audio',
            'underline_text', 'hidden_text', 'reveal_underline', 'reveal_circle'
        )


class GridRowInline(NestedStackedInline):
    """Inline for grid rows with cells nested below."""
    model = GridRow
    extra = 1  # One empty form for adding new row
    max_num = 15  # Reasonable limit for grid rows
    fields = ("row_order", "heading")
    ordering = ["row_order"]
    classes = ['collapse']
    verbose_name = "Row"
    verbose_name_plural = "Grid Rows"
    inlines = [GridCellInline]  # Nested cells inline below each row

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'row_order', 'heading', 'created_at'
        )


class SubQuestionAnswerInline(CompactTextFieldMixin, NestedTabularInline):
    """
    Inline for managing sub-questions and their answers in a simple table format.
    Similar to QuestionAnswerImage - each row represents one sub-question with its answer.
    Structure: Question Number | Sub-Question | Sub-Answer
    """
    model = SubQuestion
    extra = 1  # One empty form for adding new sub-question
    max_num = 20  # Reasonable limit for sub-questions
    fields = ("question_number", "text", "answer_text")
    ordering = ["question_number"]
    classes = ['collapse']
    verbose_name = "Sub-Question"
    verbose_name_plural = "Sub-Questions & Answers"

    def get_queryset(self, request):
        """Optimize: Load only necessary fields."""
        return super().get_queryset(request).only(
            'id', 'question_id', 'question_number', 'text', 'answer_text', 'created_at'
        )


# ============================================================================
# TEXTBOOK Q&A SYSTEM ADMIN PANEL (Decentralized for Scalability)
# ============================================================================
# These admin panels are separated into different pages to prevent
# loading massive nested hierarchies into memory simultaneously.


@admin.register(TextbookChapter)
class TextbookChapterAdmin(admin.ModelAdmin):
    """
    Admin for TextbookChapter with ChapterHeadingInline.
    
    When editing a chapter, see all headings on one page with "Add Heading" button.
    """
    list_display = ("title", "type", "textbook", "sequence_number", "heading_count")
    list_filter = ("type", "textbook", "textbook__standard")
    search_fields = ["title", "textbook__name"]
    ordering = ["textbook", "sequence_number"]
    list_per_page = 50  # Pagination
    autocomplete_fields = ["textbook"]  # Enable searchable dropdown for textbook field
    
    fieldsets = (
        (
            "Chapter Details",
            {"fields": ("textbook", "title", "type", "sequence_number")},
        ),
    )

    readonly_fields = ("heading_count",)
    inlines = [ChapterHeadingInline]  # Shows all headings for selected chapter inline

    def get_queryset(self, request):
        """Optimize: Use select_related to reduce queries."""
        return (
            super()
            .get_queryset(request)
            .select_related("textbook", "textbook__standard")
        )

    def heading_count(self, obj):
        """Display count of headings (read-only)."""
        return obj.headings.count()
    heading_count.short_description = "Headings"


@admin.register(ChapterHeading)
class ChapterHeadingAdmin(admin.ModelAdmin):
    """
    Admin for ChapterHeading with ChapterSubheadingInline.
    
    List view filtered by chapter. When editing a heading, see all subheadings
    for that heading on one page with "Add Subheading" button.
    """
    list_display = ("get_chapter", "order", "title", "subheading_count")
    list_filter = (("chapter", admin.RelatedOnlyFieldListFilter), "chapter__textbook")
    search_fields = ["title", "chapter__title"]
    list_per_page = 50  # Pagination
    ordering = ["chapter", "order"]
    
    fieldsets = (
        (
            "Heading Details",
            {"fields": ("chapter", "order", "title")},
        ),
    )

    readonly_fields = ("subheading_count",)
    raw_id_fields = ("chapter",)  # Searchable chapter field instead of dropdown
    inlines = [ChapterSubheadingInline]  # Shows all subheadings for selected heading inline

    def get_queryset(self, request):
        """Optimize: Use select_related to reduce queries."""
        return (
            super()
            .get_queryset(request)
            .select_related("chapter", "chapter__textbook")
            .only("id", "chapter_id", "order", "title", "created_at")
        )

    def get_chapter(self, obj):
        """Display chapter link in list."""
        return obj.chapter.title
    get_chapter.short_description = "Chapter"

    def subheading_count(self, obj):
        """Display count of subheadings (read-only)."""
        return obj.subheadings.count()
    subheading_count.short_description = "Subheadings"


@admin.register(ChapterSubheading)
class ChapterSubheadingAdmin(admin.ModelAdmin):
    """
    Admin for ChapterSubheading with QuestionInline.
    
    Shows questions in an inline table with "Add Question" button.
    Users can click "Change" link on any question to edit it fully with all inlines.
    """
    list_display = ("get_heading", "get_chapter", "order", "title", "question_count")
    list_filter = ("chapter", "heading", "chapter__textbook")
    search_fields = ["title", "heading__title", "chapter__title"]
    list_per_page = 100
    ordering = ["heading", "order"]
    
    fieldsets = (
        (
            "Subheading Details",
            {"fields": ("heading", "order", "title", "image", "options", "is_active", "grid_type")},
        ),
    )

    readonly_fields = ("chapter", "question_count")
    raw_id_fields = ("heading",)  # Searchable heading field instead of dropdown
    inlines = [QuestionInline]  # Now shows questions inline!

    def get_queryset(self, request):
        """Optimize: Use select_related to reduce queries."""
        return (
            super()
            .get_queryset(request)
            .select_related("heading", "heading__chapter", "chapter")
        )

    def get_heading(self, obj):
        """Display heading link in list."""
        return obj.heading.title
    get_heading.short_description = "Heading"

    def get_chapter(self, obj):
        """Display chapter in list."""
        return obj.chapter.title
    get_chapter.short_description = "Chapter"

    def question_count(self, obj):
        """Display count of questions (read-only)."""
        return obj.questions.count()
    question_count.short_description = "Questions"


@admin.register(Question)
class QuestionAdmin(CompactTextFieldMixin, NestedModelAdmin):
    """
    Admin for Question - THE KEY BOTTLENECK (Now Optimized).
    
    This is where you manage individual questions with all their related
    content (options, images, match items, etc.) as inlines.
    
    Best Practice: Load only ONE question at a time. Each inline has:
    - max_num limits to prevent loading too many related objects
    - get_queryset() with .only() to load only needed fields
    - raw_id_fields for ForeignKey relationships (search popup not dropdown)
    
    This design scales to millions of questions.
    """
    list_display = (
        "get_subheading",
        "question_number",
        "question_type",
        "short_question_text",
    )
    list_filter = ("question_type", "difficulty", "chapter", "chapter__textbook")
    search_fields = [
        "question_text",
        "subheading__title",
        "chapter__title",
        "question_number",
    ]
    list_per_page = 50  # Load 50 questions per page (prevents 1000s in memory)
    ordering = ["subheading", "question_number"]
    
    # ── Main question fields ────────────────────────────────────────────────
    fieldsets = (
        (
            "Question Basics",
            {
                "fields": (
                    "subheading",
                    "question_number",
                    "question_type",
                    ("marks", "difficulty"),
                    "is_active",
                )
            },
        ),
        (
            "Question Content",
            {
                "fields": (
                    "question_text",
                    "question_text_linebreak",
                    "question_audio",
                )
            },
        ),
        (
            "Answer",
            {
                "fields": (
                    "answer_text",
                    "answer_text_linebreak",
                    "explanation",
                    "answer_audio",
                )
            },
        ),
        (
            "Additional Info",
            {"fields": ("hint", "hint_image"), "classes": ("collapse",)},
        ),
        (
            "System Fields",
            {
                "fields": ("chapter",),
                "classes": ("collapse",),
                "description": "Auto-filled for query optimization",
            },
        ),
    )

    readonly_fields = ("chapter",)

    # ── Inlines: Only direct children, no nested inlines ──────────────────
    inlines = [
        QuestionImageInline,
        OptionInline,
        MatchLeftInline,
        MatchRightInline,
        MatchAnswerInline,
        GridRowInline,
        QuestionAnswerImageInline,
        QuestionAnswerVideoInline,
        SubQuestionAnswerInline,
    ]

    def get_queryset(self, request):
        """
        CRITICAL: Optimize question list view to prevent N+1 queries.
        
        - select_related: Load chapter/subheading/heading metadata (ForeignKeys)
        - defer: Avoid loading large text fields when not viewing single object
        """
        return (
            super()
            .get_queryset(request)
            .select_related(
                "subheading",
                "subheading__heading",
                "subheading__heading__chapter",
                "chapter",
            )
            .defer("question_text", "answer_text", "hint")  # Load on demand in change view
        )

    def get_object(self, request, object_id, from_field=None):
        """
        Optimize single object retrieval (when viewing change page).
        Uses prefetch_related to load all related objects efficiently.
        """
        queryset = self.get_queryset(request)
        
        # Prefetch all related objects to avoid N+1 queries on inlines
        queryset = queryset.prefetch_related(
            Prefetch(
                'options',
                queryset=Option.objects.all().only(
                    'id', 'question_id', 'option_number', 'option_text', 'is_correct', 'order'
                )
            ),
            Prefetch(
                'images',
                queryset=QuestionImage.objects.all().only(
                    'id', 'question_id', 'order', 'image', 'alt_text'
                )
            ),
            Prefetch(
                'match_left_items',
                queryset=MatchLeft.objects.all().only(
                    'id', 'question_id', 'item_number', 'item_text', 'image', 'order'
                )
            ),
            Prefetch(
                'match_right_items',
                queryset=MatchRight.objects.all().only(
                    'id', 'question_id', 'item_number', 'item_text', 'image', 'order'
                )
            ),
            Prefetch(
                'match_answers',
                queryset=MatchAnswer.objects.all().select_related(
                    'left_item', 'right_item'
                ).only(
                    'id', 'question_id', 'left_item_id', 'right_item_id', 'pair_number', 'image'
                )
            ),
            Prefetch(
                'grid_rows',
                queryset=GridRow.objects.all().prefetch_related(
                    Prefetch(
                        'cells',
                        queryset=GridCell.objects.all().only(
                            'id', 'row_id', 'column_number', 'text', 'image', 'audio',
                            'underline_text', 'hidden_text', 'reveal_underline', 'reveal_circle'
                        )
                    )
                ).only('id', 'question_id', 'row_order')
            ),
            Prefetch(
                'answer_images',
                queryset=QuestionAnswerImage.objects.all().only(
                    'id', 'question_id', 'order', 'image', 'alt_text'
                )
            ),
            Prefetch(
                'answer_videos',
                queryset=QuestionAnswerVideo.objects.all().only(
                    'id', 'question_id', 'order', 'video', 'video_type', 'title', 'description'
                )
            ),
            Prefetch(
                'subquestions',
                queryset=SubQuestion.objects.all().only(
                    'id', 'question_id', 'question_number', 'text', 'answer_text'
                )
            ),
        )

        model = queryset.model
        field = (
            model._meta.pk if from_field is None else model._meta.get_field(from_field)
        )
        try:
            object_id = field.to_python(object_id)
            return queryset.get(**{field.name: object_id})
        except (model.DoesNotExist, ValidationError, ValueError):
            return None

    def get_subheading(self, obj):
        """Display subheading in list view."""
        return f"{obj.subheading.heading.title} > {obj.subheading.title}"
    get_subheading.short_description = "Subheading"

    def short_question_text(self, obj):
        """Display truncated question text."""
        return obj.question_text[:60] + ("..." if len(obj.question_text) > 60 else "")
    short_question_text.short_description = "Question"


# ============================================================================
# COLORING FEASIBILITY TESTING ADMIN
# ============================================================================

@admin.register(ColoringQuestion)
class ColoringQuestionAdmin(ModelAdmin):
    """
    Django Admin for Coloring Question Management.
    
    Features:
    - Create new coloring questions with title and template image
    - Upload and manage template images
    - View user submitted colored images (READ-ONLY)
    - Admin review status (Accept/Reject/Not Checked)
    - Filter by status
    - Automatic image overwriting on resubmission
    
    IMPORTANT: colored_image is READ-ONLY. Only users can submit via API.
    """
    list_display = [
        'id',
        'title',
        'status_badge',
        'updated_at',
    ]
    
    list_filter = [
        'status',
        'created_at',
        'updated_at',
    ]
    
    search_fields = [
        'id',
        'title',
    ]
    
    readonly_fields = [
        'id',
        'created_at',
        'updated_at',
        'colored_image',  # READ-ONLY: Users submit via API only
    ]
    
    list_per_page = 25
    ordering = ['-updated_at']
    
    def status_badge(self, obj):
        """Display status as a colored badge"""
        status_colors = {
            'not_checked': '#FFA500',  # Orange
            'accept': '#4CAF50',       # Green
            'reject': '#F44336',       # Red
        }
        status_labels = {
            'not_checked': '⏳ Not Checked',
            'accept': '✓ Accept',
            'reject': '✗ Reject',
        }
        
        color = status_colors.get(obj.status, '#999')
        label = status_labels.get(obj.status, obj.status)
        
        return format_html(
            '<span style="background-color: {color}; color: white; padding: 5px 10px; border-radius: 3px; font-weight: bold;">{label}</span>',
            color=color,
            label=label,
        )
    status_badge.short_description = 'Status'
    
    def get_queryset(self, request):
        """Optimize queryset to load images efficiently"""
        queryset = super().get_queryset(request)
        return queryset.only(
            'id', 
            'title', 
            'template_image', 
            'colored_image', 
            'status', 
            'created_at',
            'updated_at'
        )
    
    def get_fieldsets(self, request, obj=None):
        """Show different fieldsets for add (create) vs. change (edit) views"""
        if obj is None:  # Add form (creating new)
            return (
                ('[Testing] Coloring Question', {
                    'fields': ('title',),
                    'description': 'Create a new coloring question. ID will be auto-generated.'
                }),
                ('Template Image', {
                    'fields': ('template_image',),
                    'description': 'Upload the original template image that users will color'
                }),
            )
        else:  # Change form (editing existing)
            return (
                ('[Testing] Coloring Question', {
                    'fields': ('id', 'title'),
                    'description': 'ID is auto-generated. This is a temporary testing module for coloring feasibility.'
                }),
                ('Template Image', {
                    'fields': ('template_image',),
                    'description': 'Upload the original template image that users will color. Click the image URL to view.'
                }),
                ('User Submission (Read-Only)', {
                    'fields': ('colored_image', 'status'),
                    'description': 'User-submitted colored image (via API only). Status: set to Accept/Reject after admin review. Click the image URL to view.'
                }),
                ('Metadata', {
                    'fields': ('created_at', 'updated_at'),
                    'classes': ('collapse',),
                }),
            )
    
    def has_add_permission(self, request):
        """Allow creating new coloring questions"""
        return True
    
    def has_change_permission(self, request, obj=None):
        """Allow editing coloring questions"""
        return True
    
    def has_delete_permission(self, request, obj=None):
        """Allow deleting coloring questions"""
        return True
    
    def has_view_permission(self, request, obj=None):
        """Allow viewing coloring questions"""
        return True


# ============================================================================
# SUB-QUESTION AND SUB-ANSWER ADMIN
# ============================================================================

@admin.register(SubQuestion)
class SubQuestionAdmin(CompactTextFieldMixin, admin.ModelAdmin):
    """Admin for Sub-Questions - managed individually or via Question inline."""
    list_display = ["get_question_number", "question_number", "short_text", "short_answer"]
    list_filter = ("question", "created_at")
    search_fields = ["text", "answer_text", "question__question_text", "question__question_number"]
    list_per_page = 50
    ordering = ["question", "question_number"]
    
    fieldsets = (
        (
            "Sub-Question Basics",
            {
                "fields": (
                    "question",
                    "question_number",
                    "text",
                )
            },
        ),
        (
            "Answer",
            {
                "fields": (
                    "answer_text",
                )
            },
        ),
    )
    
    raw_id_fields = ("question",)
    
    def get_queryset(self, request):
        """Optimize: Use select_related to reduce queries."""
        return (
            super()
            .get_queryset(request)
            .select_related("question")
        )
    
    def get_question_number(self, obj):
        """Display parent question number."""
        return f"Q{obj.question.question_number}"
    get_question_number.short_description = "Question"
    
    def short_text(self, obj):
        """Display truncated sub-question text."""
        return obj.text[:60] + ("..." if len(obj.text) > 60 else "")
    short_text.short_description = "Sub-Question"
    
    def short_answer(self, obj):
        """Display truncated answer text."""
        return obj.answer_text[:60] + ("..." if len(obj.answer_text) > 60 else "")
    short_answer.short_description = "Answer"
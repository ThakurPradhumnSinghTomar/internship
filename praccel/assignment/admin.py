# praccel/assignment/admin.py
import re
import uuid
from datetime import datetime

import requests
from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin import ModelAdmin, SimpleListFilter, TabularInline
from django.db.models import Count, TextField
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from nested_admin import NestedModelAdmin, NestedStackedInline, NestedTabularInline
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry

from praccel.assignment.models import (
    Assignment,
    ColoringSubmission,
    Expert,
    Meaning,
    PartsOfSpeechDetail,
    QuizQuestion,
    QuizQuestionOption,
    QuizSubmission,
    ReadingContent,
    ReadingContentAudios,
    ReadingContentImages,
    ReadingContentMeaningMapping,
    ReadingContentWCPMMapping,
    ReadingContentWordsMapping,
    StudentQuizMap,
    StudentQuizResponse,
    StudentReadingContentMap,
    SubmittedRecordings,
    TrialRecordings,
    UserReadingProgress,
    WordContent,
    WordContentAudios,
    WordContentVoicemakerAudios,
)
from praccel.school.models import Textbook





@admin.register(TrialRecordings)
class TrialRecordingAdmin(admin.ModelAdmin):
    list_display = ["uuid", "score", "attempts", "created_at"]
    list_filter = ["created_at", "score"]
    search_fields = ["transcribed_text"]
    date_hierarchy = "created_at"
    readonly_fields = ["uuid", "score", "transcribed_text", "attempts", "created_at"]

    raw_id_fields = ["reading_content", "misspelled_word_mappings"]


class ExpertFilter(admin.SimpleListFilter):
    title = _("Expert")
    parameter_name = "expert"

    def lookups(self, request, model_admin):
        # Get unique experts that have word content audios
        experts = (
            Expert.objects.filter(word_content_audios__isnull=False)
            .distinct()
            .values_list("id", "expert_name")
        )
        return [(expert_id, name) for expert_id, name in experts]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(expert_audios__expert__id=self.value()).distinct()
        return queryset


# Register your models here.
@admin.register(Assignment)
class AssignmentAdmin(ModelAdmin):
    list_display = [
        "code",
        "get_assignment_type",
        "standard",
        "academic_year",
        "section",
        "teacher",
        "given_date",
    ]
    search_fields = ["code"]
    list_select_related = [
        "standard",
        "section",
        "section__standard",
        "section__school_branch",
        "section__school_branch__school",
        "teacher",
        "teacher__user",
    ]

    @admin.display(description="Assignment Type")
    def get_assignment_type(self, obj):
        return ("%s" % (obj.type)).upper()


@admin.register(ReadingContentWCPMMapping)
class ReadingContentWCPMMappingAdmin(ModelAdmin):
    list_display = ["standard", "min_wcpm", "max_wcpm", "max_words", "upload_to"]
    search_fields = ["=standard__name"]


class ReadingContentWordsMappingsInline(NestedTabularInline):
    autocomplete_fields = ["word_content"]
    extra = 1
    model = ReadingContentWordsMapping
    list_select_related = ["word_content"]


class ReadingContentAudiosInline(NestedTabularInline):
    model = ReadingContentAudios
    extra = 0
    fields = ["expert", "expert_audio", "default", "expert_audio_player", "timed_transcript"]
    readonly_fields = ["expert_audio_player"]


class WordContentAudiosInline(NestedTabularInline):
    model = WordContentAudios
    extra = 0
    list_display = []
    fields = ["expert", "expert_audio", "default"]
    fields = ["expert", "expert_audio", "default", "expert_audio_player"]
    readonly_fields = ["expert_audio_player"]


class ReadingContentImagesInline(NestedTabularInline):
    model = ReadingContentImages
    extra = 1
    fields = [
        "word_index",
        "high_resolution",
        "medium_resolution",
        "low_resolution",
        "high_res_preview",
        "medium_res_preview",
        "low_res_preview",
    ]
    readonly_fields = ["high_res_preview", "medium_res_preview", "low_res_preview"]
    can_delete = True


class WordCountMismatchFilter(admin.SimpleListFilter):
    title = _("Word Count")
    parameter_name = "word_count_mismatch"

    def lookups(self, request, model_admin):
        return [
            ("complete", _("Complete")),
            ("incomplete", _("Incomplete")),
        ]

    def queryset(self, request, queryset):
        # Annotate queryset with the number of related words
        queryset = queryset.annotate(word_count_m2m=Count("words"))

        # Filter content word count using regex to count words
        def count_words(text):
            return len(re.findall(r"\b\w+\b", text)) if text else 0

        # Separate content into matching and mismatching cases
        matching_ids = []
        mismatching_ids = []

        for obj in queryset:
            content_word_count = count_words(obj.content)
            if content_word_count == obj.word_count_m2m:
                matching_ids.append(obj.id)
            else:
                mismatching_ids.append(obj.id)

        if self.value() == "complete":
            return queryset.filter(id__in=matching_ids)
        elif self.value() == "incomplete":
            return queryset.filter(id__in=mismatching_ids)

        return queryset


@admin.register(StudentQuizMap)
class StudentQuizMapAdmin(admin.ModelAdmin):
    list_display = [
        "student",
        "quiz_question",
        "assignment",
        "score",
        "completed",
        "completed_at",
    ]
    search_fields = ["student__name", "quiz_question__question_text", "assignment__id"]
    list_filter = ["completed", "assignment__academic_year"]
    ordering = ["-completed_at"]


@admin.register(StudentQuizResponse)
class StudentQuizResponseAdmin(admin.ModelAdmin):
    list_display = [
        "student_quiz",
        "question",
        "selected_option",
        "is_correct",
        "response_time",
    ]
    search_fields = [
        "student_quiz__student__name",
        "question__question_text",
        "selected_option__option_text",
    ]
    list_filter = ["is_correct", "question__reading_content__title"]
    ordering = ["-response_time"]


class CompactTextFieldMixin:
    """Mixin to minimize textarea heights for TextFields"""
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if isinstance(db_field, TextField):
            kwargs['widget'] = forms.Textarea(attrs={'rows': 3, 'cols': 80})
        return super().formfield_for_dbfield(db_field, request, **kwargs)


class QuizQuestionOptionInline(CompactTextFieldMixin, NestedTabularInline):
    model = QuizQuestionOption
    extra = 1
    show_change_link = True
    fields = ["option_index", "text", "is_correct", "explanation", "image"]
    readonly_fields = []
    
    def get_queryset(self, request):
        # Ensure options are ordered by option_index
        return super().get_queryset(request).order_by("option_index")


class QuizQuestionInline(CompactTextFieldMixin, NestedTabularInline):
    model = QuizQuestion
    fields = ["question_number", "text", "image", "hint", "tip_text", "tip_image"]
    extra = 1
    show_change_link = True
    search_fields = ["text"]
    can_delete = True
    classes = ("collapse",)
    
    def get_queryset(self, request):
        # Ensure questions are ordered by question number
        return super().get_queryset(request).order_by("question_number")


@admin.register(QuizQuestion)
class QuizQuestionAdmin(CompactTextFieldMixin, NestedModelAdmin):
    inlines = [QuizQuestionOptionInline]
    fields = ["reading_content", "question_number", "question_type", "question_subtype", "text", "image", "hint", "tip_text", "tip_image"]
    list_display = ["reading_content", "question_number", "question_type", "question_subtype", "get_question_text_preview"]
    list_filter = ["reading_content", "question_type"]
    search_fields = ["text", "reading_content__title"]
    
    def get_queryset(self, request):
        return super().get_queryset(request).order_by("reading_content", "question_number")
    
    def get_question_text_preview(self, obj):
        """Display truncated question text to avoid excessive spacing in list view."""
        max_length = 50
        text = obj.text.strip() if obj.text else ""
        if len(text) > max_length:
            return f"{text[:max_length]}..."
        return text
    get_question_text_preview.short_description = "Question Text"


class MeaningInline(NestedStackedInline):
    model = Meaning
    extra = 1


@admin.register(Meaning)
class MeaningAdmin(ModelAdmin):
    list_display = ["word_phrase", "type", "generic_meaning", "example"]
    search_fields = ["word_phrase", "type"]
    
    fieldsets = (
        ("Word Information", {
            "fields": (
                "word_phrase",
                "type",
                "root_word",
            )
        }),
        
        ("Meaning Definition", {
            "fields": (
                "generic_meaning",
                "example",
                "media",
            )
        }),
        
        ("Translation of Generic Meaning", {
            "fields": (
                "generic_meaning_kannada",
                "generic_meaning_kannada_linebreaks",
                "generic_meaning_marathi",
                "generic_meaning_marathi_linebreaks",
                "generic_meaning_urdu",
                "generic_meaning_urdu_linebreaks",
                "generic_meaning_hindi",
                "generic_meaning_hindi_linebreaks",
            ),
            "description": "Provide language-specific translations of the word's generic meaning."
        }),
    )

    # --- 🧠 Custom search prioritization ---
    def get_search_results(self, request, queryset, search_term):
        queryset, use_distinct = super().get_search_results(
            request, queryset, search_term
        )

        if search_term:
            # Explicitly order by match priority using Case/When
            from django.db.models import Case, IntegerField, Value, When

            queryset = queryset.annotate(
                match_priority=Case(
                    When(word_phrase__iexact=search_term, then=Value(1)),
                    When(word_phrase__istartswith=search_term, then=Value(2)),
                    default=Value(3),
                    output_field=IntegerField(),
                )
            ).order_by("match_priority", "word_phrase")

        return queryset, use_distinct


class ReadingContentMeaningMappingInline(NestedTabularInline):
    model = ReadingContentMeaningMapping
    autocomplete_fields = ["meaning"]
    fields = ["meaning", "passage_meaning", "passage_meaning_kannada", "passage_meaning_marathi", "passage_meaning_urdu", "passage_meaning_hindi", "index"]
    extra = 1
    show_change_link = True
    search_fields = ["meaning"]


class TextbookFilter(SimpleListFilter):
    title = "Textbook"
    parameter_name = "textbook"

    def lookups(self, request, model_admin):
        return [(tb.id, tb.name) for tb in Textbook.objects.all()]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(textbook_chapter__textbook__id=self.value())
        return queryset


# ========== Activity Flow: Quiz & Coloring Submission Inlines ==========

class QuizSubmissionInline(NestedTabularInline):
    """Inline to view and manage quiz submissions from students"""
    model = QuizSubmission
    extra = 0
    can_delete = True
    readonly_fields = [
        "student",
        "assignment",
        "score_percent",
        "submitted_at",
        "submission_data",
    ]
    fields = ["student", "assignment", "score_percent", "submitted_at"]
    
    def has_add_permission(self, request, obj=None):
        return False
    
    def has_delete_permission(self, request, obj=None):
        # Allow admins to delete student submissions
        return request.user.is_staff


class ColoringSubmissionInline(NestedTabularInline):
    """Inline to view and manage coloring submissions from students"""
    model = ColoringSubmission
    extra = 0
    can_delete = True
    readonly_fields = [
        "student",
        "assignment",
        "colored_image",
        "submitted_at",
        "image_preview",
    ]
    fields = ["student", "assignment", "image_preview", "submitted_at"]
    
    def has_add_permission(self, request, obj=None):
        return False
    
    def has_delete_permission(self, request, obj=None):
        # Allow admins to delete student submissions
        return request.user.is_staff
    
    def image_preview(self, obj):
        """Display a preview of the colored image"""
        if obj.colored_image:
            return mark_safe(
                f'<img src="{obj.colored_image.url}" width="100" height="100" style="object-fit: contain;" />'
            )
        return "-"
    image_preview.short_description = "Preview"


@admin.register(ReadingContent)
class ReadingContentAdmin(NestedModelAdmin):
    autocomplete_fields = ["wcpm_map", "textbook_chapter"]
    inlines = [
        ReadingContentAudiosInline,
        ReadingContentWordsMappingsInline,
        ReadingContentMeaningMappingInline,
        ReadingContentImagesInline,
        QuizQuestionInline,
    ]
    list_display = [
        "title",
        "active",
        "highlight_status",
        "mismatch_status",
        "type",
        "content",
        "trial",
        "get_textbook_chapter",
        "line_breaks",
        "wcpm_map",
        "standard",
        "sequence_number",
        "locale_language",
    ]
    search_fields = ["title", "content"]
    list_select_related = ["wcpm_map", "wcpm_map__standard", "standard"]
    list_filter = [
        "active",
        "highlight_mismatch",
        "highlight_enabled",
        "type",
        "locale_language",
        "trial",
        WordCountMismatchFilter,
        TextbookFilter,
    ]
    fieldsets = (
        ("Reading Content Details", {
            "fields": (
                "active",
                "trial",
                "highlight_enabled",
                "highlight_mismatch",
                "title",
                "content",
                "type",
                "standard",
                "sequence_number",
                "locale_language",
                "line_breaks",
            )
        }),

        ("Content Explanation", {
            "fields": (
                "explanation",
                "explanation_line_breaks",
                "explanation_of_content_kannada",
                "explanation_of_content_kannada_linebreaks",
                "explanation_of_content_marathi",
                "explanation_of_content_marathi_linebreaks",
                "explanation_of_content_urdu",
                "explanation_of_content_urdu_linebreaks",
                "explanation_of_content_hindi",
                "explanation_of_content_hindi_linebreaks",
            )
        }),

        ("Content Translation", {
            "fields": (
                "content_translation_kannada",
                "content_translation_kannada_linebreaks",
                "content_translation_marathi",
                "content_translation_marathi_linebreaks",
                "content_translation_urdu",
                "content_translation_urdu_linebreaks",
                "content_translation_hindi",
                "content_translation_hindi_linebreaks",
            )
        }),

        ("Text Formatting & Highlights", {
            "fields": (
                "bold_word_indices",
                "italics_indices",
                "hp_word_indices",
                "lp_word_indices",
                "pause_word_indices",
            )
        }),

        ("Textbook Information", {
            "fields": (
                "textbook_chapter",
                "sub_chapter_number",
                "sub_chapter_name",
                "page_number",
            )
        }),

        ("Reading Level (WCPM)", {
            "fields": (
                "wcpm_map",
            )
        }),

        ("Activity Flow: Quiz & Coloring", {
            "fields": (
                "quiz_status",
                "coloring_status",
                "coloring_image_url",
                "submitted_coloring_image_url",
            ),
            "description": _("Configure quiz and coloring activity status (locked/unlocked/submitted) and coloring template image for activity flow features."),
            "classes": ("collapse",),
        }),
    )

    @admin.display(description="HL")
    def highlight_status(self, obj):
        return obj.highlight_enabled

    @admin.display(description="MM")
    def mismatch_status(self, obj):
        return obj.highlight_mismatch

    class ReadingContentAdminForm(forms.ModelForm):
        class Meta:
            model = ReadingContent
            fields = "__all__"
            labels = {
                "standard": "Actual Standard",
            }

    form = ReadingContentAdminForm

    def get_textbook_chapter(self, obj):
        return obj.textbook_chapter.title if obj.textbook_chapter else "-"

    get_textbook_chapter.short_description = "Chapter"

    def word_count(self, obj):
        if not obj.content:
            return 0
        return len(obj.content.split())

    word_count.short_description = "Word Count"

    # ---- Custom Admin Action ----
    @admin.action(
        description="Delete all ReadingContentWordsMapping for selected ReadingContent"
    )
    def delete_words_mappings(self, request, queryset):
        total_deleted = 0
        for reading_content in queryset:
            deleted_count, _ = ReadingContentWordsMapping.objects.filter(
                reading_content=reading_content
            ).delete()
            total_deleted += deleted_count
        self.message_user(
            request,
            f"Deleted {total_deleted} ReadingContentWordsMapping(s) related to selected ReadingContent.",
            messages.SUCCESS,
        )

    @admin.action(description="Toggle highlighting on/off")
    def toggle_highlighting(self, request, queryset):
        updated = 0
        for obj in queryset:
            obj.highlight_enabled = not obj.highlight_enabled
            obj.save(update_fields=["highlight_enabled"])
            updated += 1

        self.message_user(
            request,
            f"Toggled highlighting for {updated} items.",
            messages.SUCCESS,
        )

    actions = ["delete_words_mappings", "toggle_highlighting"]


@admin.register(WordContent)
class WordContentAdmin(NestedModelAdmin):
    list_display = [
        "word",
        "part_of_speech",
        # "pronunciation",
        "get_expert_names",
        "get_expert_audio_names",
    ]
    inlines = [WordContentAudiosInline]
    fields = (
        "word",
        "part_of_speech",
        "pronunciation",
        "standard",
    )
    list_filter = ["part_of_speech", ExpertFilter]
    search_fields = (
        "word",
        "part_of_speech",
    )

    def get_expert_names(self, obj):
        experts = (
            obj.expert_audios.all()
            .select_related("expert")
            .values_list("expert__expert_name", flat=True)
        )
        return ", ".join(experts) if experts else "-"

    get_expert_names.short_description = "Expert Names"

    def get_expert_audio_names(self, obj):
        audio_names = obj.expert_audios.all().values_list("expert_audio", flat=True)
        return (
            ", ".join([audio.split("/")[-1] for audio in audio_names])
            if audio_names
            else "-"
        )

    get_expert_audio_names.short_description = "Audio File Names"

    # --- 🧠 Custom search prioritization ---
    def get_search_results(self, request, queryset, search_term):
        queryset, use_distinct = super().get_search_results(
            request, queryset, search_term
        )

        if search_term:
            # Explicitly order by match priority using Case/When
            from django.db.models import Case, IntegerField, Value, When

            queryset = queryset.annotate(
                match_priority=Case(
                    When(word__iexact=search_term, then=Value(1)),
                    When(word__istartswith=search_term, then=Value(2)),
                    default=Value(3),
                    output_field=IntegerField(),
                )
            ).order_by("match_priority", "word")

        return queryset, use_distinct


@admin.register(StudentReadingContentMap)
class StudentReadingContentMapAdmin(ModelAdmin):
    list_display = ["assignment", "student_username", "reading_content"]
    search_fields = ["assignment__code", "student__user__username"]
    list_select_related = ["assignment", "student", "student__user", "reading_content"]
    list_filter = ["reading_content__textbook_chapter__textbook"]


@admin.register(SubmittedRecordings)
class SubmittedRecordingsContentMapAdmin(ModelAdmin):
    list_display = [
        "reading_content",
        "student_username",
        "recording_player",
        "is_submitted",
        "created",
        "listened_to_expert",
        "wpm",
        "intensity",
        "pronunciation",
        "accuracy",
        "completeness",
        "fluency",
        "score",
        "rating",
        "review",
    ]
    search_fields = ["assignment__code", "student__user__username"]
    exclude = ["misspelled_words", "recording"]
    readonly_fields = (
        "student",
        "assignment",
        "reading_content",
        "recording_player",
        "mistaken_words",
        "stt_response",
        "is_submitted",
        "listened_to_expert",
        "wpm",
        "intensity",
        "pronunciation",
        "accuracy",
        "completeness",
        "fluency",
        "score",
        "rating",
        "read_review",
        "review",
        "review_given_date",
    )
    list_per_page = 10
    list_select_related = (
        "reading_content",
        "student",
        "student__user",
    )
    list_filter = ["reading_content__textbook_chapter__textbook"]

    class Media:
        css = {"all": ("css/nowrap.css",)}


# ========== Activity Flow: Quiz & Coloring Submission Admins ==========

@admin.register(QuizSubmission)
class QuizSubmissionAdmin(ModelAdmin):
    """Admin interface for quiz submissions from students"""
    list_display = [
        "student_name",
        "reading_content_title",
        "score_percent",
        "assignment_code",
        "submitted_at",
    ]
    search_fields = [
        "student__user__username",
        "student__user__first_name",
        "reading_content__title",
        "assignment__code",
    ]
    list_filter = [
        "submitted_at",
        "score_percent",
        "reading_content__standard",
        "assignment__academic_year",
    ]
    readonly_fields = [
        "student",
        "reading_content",
        "assignment",
        "score_percent",
        "quiz_stats_display",
        "quiz_questions_and_answers",
        "submitted_at",
    ]
    fields = [
        "student",
        "reading_content",
        "assignment",
        "quiz_stats_display",
        "quiz_questions_and_answers",
        "submitted_at",
    ]
    list_select_related = [
        "student",
        "student__user",
        "reading_content",
        "assignment",
    ]
    date_hierarchy = "submitted_at"
    ordering = ["-submitted_at"]
    list_per_page = 20

    def has_add_permission(self, request):
        """Allow manual addition through admin interface"""
        return True

    def has_delete_permission(self, request, obj=None):
        """Allow deletion only for superusers"""
        return request.user.is_superuser

    @admin.display(description="Student", ordering="student__user__username")
    def student_name(self, obj):
        return f"{obj.student.user.username} ({obj.student.user.get_full_name()})"

    @admin.display(description="Reading Content", ordering="reading_content__title")
    def reading_content_title(self, obj):
        return obj.reading_content.title

    @admin.display(description="Assignment", ordering="assignment__code")
    def assignment_code(self, obj):
        return obj.assignment.code

    @admin.display(description="Quiz Statistics")
    def quiz_stats_display(self, obj):
        """Display quiz submission statistics"""
        try:
            data = obj.submission_data
            if not data or not data.get("question_attempts"):
                return mark_safe("<p style='color: var(--text-quiet);'>No submission data available</p>")
            
            attempts = data.get("question_attempts", [])
            total_questions = len(attempts)
            
            # Safely count correct answers
            correct_answers = 0
            for q in attempts:
                final_opt = q.get("final_selected_option")
                options = q.get("options", [])
                if final_opt is not None and isinstance(final_opt, int) and final_opt < len(options):
                    if options[final_opt].get("is_correct"):
                        correct_answers += 1
            
            hint_used_count = sum(1 for q in attempts if q.get("hint_used"))
            total_attempts = sum(q.get("attempts", 0) for q in attempts)
            total_score = sum(q.get("score_awarded", 0) for q in attempts)
            
            stats_html = f"""
            <div style="background: var(--body-bg); padding: 15px; border-radius: 4px; border: 1px solid var(--border-color); margin: 10px 0;">
                <h4 style="margin-top: 0; color: var(--text-quiet);">📊 Submission Summary</h4>
                <table style="width: 100%; border-collapse: collapse; margin-top: 10px;">
                    <tr style="background: rgba(33, 150, 243, 0.1);">
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-quiet);"><strong>Total Questions</strong></td>
                        <td style="padding: 10px; border: 1px solid var(--border-color); font-weight: bold; color: #2196F3;">{total_questions}</td>
                    </tr>
                    <tr style="background: var(--body-bg);">
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-quiet);"><strong>Correct Answers</strong></td>
                        <td style="padding: 10px; border: 1px solid var(--border-color); font-weight: bold; color: #4CAF50;">{correct_answers}/{total_questions}</td>
                    </tr>
                    <tr style="background: rgba(76, 175, 80, 0.1);">
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-quiet);"><strong>Final Score</strong></td>
                        <td style="padding: 10px; border: 1px solid var(--border-color); font-weight: bold; color: #FF5722; font-size: 18px;">{obj.score_percent:.1f}%</td>
                    </tr>
                    <tr style="background: var(--body-bg);">
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-quiet);"><strong>Total Attempts</strong></td>
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-regular);">{total_attempts}</td>
                    </tr>
                    <tr style="background: rgba(156, 39, 176, 0.1);">
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-quiet);"><strong>Hints Used</strong></td>
                        <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--text-regular);">{hint_used_count}</td>
                    </tr>
                </table>
            </div>
            """
            return mark_safe(stats_html)
        except Exception as e:
            from html import escape
            return mark_safe(f"<p style='color: var(--text-error);'>Error loading quiz statistics: {escape(str(e))}</p>")

    @admin.display(description="Quiz Questions & Answers")
    def quiz_questions_and_answers(self, obj):
        """Display all quiz questions with student's answers and correct answers"""
        from html import escape
        
        try:
            data = obj.submission_data
            if not data or not data.get("question_attempts"):
                return mark_safe("<p style='color: var(--text-quiet);'>No submission data available</p>")
            
            attempts = data.get("question_attempts", [])
            html = '<div style="margin-top: 20px; background: var(--body-bg); padding: 15px; border-radius: 4px;">'
            
            for idx, question in enumerate(attempts, 1):
                try:
                    q_text = escape(str(question.get("question_text", "Question text not available")))
                    q_type = escape(str(question.get("question_type", "unknown")).upper())
                    hint = escape(str(question.get("hint", "No hint")))
                    student_attempt = question.get("final_selected_option")
                    hints_used = "✓ Yes" if question.get("hint_used") else "✗ No"
                    attempts_count = question.get("attempts", 0)
                    score = question.get("score_awarded", 0)
                    options = question.get("options", [])
                    
                    # Find correct answer
                    correct_idx = None
                    for opt_idx, opt in enumerate(options):
                        if opt.get("is_correct"):
                            correct_idx = opt_idx
                            break
                    
                    # Determine if student answered correctly
                    is_correct = student_attempt == correct_idx if student_attempt is not None else False
                    status_color = "#4CAF50" if is_correct else "#F44336"
                    status_text = "✓ CORRECT" if is_correct else "✗ INCORRECT"
                    status_bg = "rgba(76, 175, 80, 0.15)" if is_correct else "rgba(244, 67, 54, 0.15)"
                    
                    html += f"""
                <div style="background: var(--form-row-bg); border: 1px solid var(--border-color); border-radius: 6px; padding: 15px; margin-bottom: 15px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                        <div>
                            <h4 style="margin: 0 0 5px 0; color: var(--text-regular);">Q{idx}: {q_text}</h4>
                            <span style="background: var(--body-quiet-bg); padding: 3px 10px; border-radius: 3px; font-size: 11px; font-weight: bold; color: var(--text-quiet);">{q_type}</span>
                        </div>
                        <div style="text-align: right;">
                            <div style="color: {status_color}; font-weight: bold; font-size: 16px; background: {status_bg}; padding: 8px 12px; border-radius: 4px;">{status_text}</div>
                            <div style="font-size: 13px; color: var(--text-quiet); margin-top: 5px;">Score: <strong style="color: {status_color}; font-size: 14px;">{score}</strong> pts</div>
                        </div>
                    </div>
                    
                    <table style="width: 100%; border-collapse: collapse; margin-top: 12px;">
                        <thead>
                            <tr style="background: rgba(33, 150, 243, 0.15); border-bottom: 2px solid var(--border-color);">
                                <th style="padding: 10px; text-align: left; color: var(--text-quiet); font-weight: bold;">Option</th>
                                <th style="padding: 10px; text-align: left; color: var(--text-quiet); font-weight: bold;">Text</th>
                                <th style="padding: 10px; text-align: center; color: var(--text-quiet); font-weight: bold; width: 120px;">Status</th>
                            </tr>
                        </thead>
                        <tbody>
                    """
                    
                    # Add options
                    for opt_idx, opt in enumerate(options):
                        opt_text = escape(str(opt.get("text", "")))
                        is_student_choice = opt_idx == student_attempt
                        is_correct_opt = opt.get("is_correct", False)
                        
                        # Generate option label (A, B, C, etc. or numeric if more than 26)
                        if opt_idx < 26:
                            opt_label = chr(65 + opt_idx)
                        else:
                            opt_label = str(opt_idx + 1)
                        
                        # Determine row color based on dark/light mode compatibility
                        if is_correct_opt and is_student_choice:
                            row_color = "rgba(76, 175, 80, 0.2)"  # Green - student got it right
                            marker = '<span style="background: #4CAF50; color: white; padding: 4px 8px; border-radius: 3px; font-weight: bold; font-size: 11px;">✓ Student picked (CORRECT)</span>'
                        elif is_correct_opt:
                            row_color = "rgba(76, 175, 80, 0.1)"  # Light green - correct answer but student didn't pick
                            marker = '<span style="background: #4CAF50; color: white; padding: 4px 8px; border-radius: 3px; font-weight: bold; font-size: 11px;">✓ Correct Answer</span>'
                        elif is_student_choice:
                            row_color = "rgba(244, 67, 54, 0.2)"  # Light red - student's wrong choice
                            marker = '<span style="background: #F44336; color: white; padding: 4px 8px; border-radius: 3px; font-weight: bold; font-size: 11px;">✗ Student picked</span>'
                        else:
                            row_color = "transparent"  # Transparent - not picked
                            marker = '<span style="color: var(--text-quiet);">—</span>'
                        
                        html += f"""
                            <tr style="background: {row_color}; border-bottom: 1px solid var(--border-color);">
                                <td style="padding: 10px; font-weight: bold; width: 60px; color: #2196F3;">({opt_label})</td>
                                <td style="padding: 10px; color: var(--text-regular);">{opt_text}</td>
                                <td style="padding: 10px; text-align: center;">{marker}</td>
                            </tr>
                        """
                    
                    html += f"""
                        </tbody>
                    </table>
                    
                    <div style="margin-top: 12px; display: grid; grid-template-columns: 1fr 1fr;  gap: 10px;">
                        <div style="padding: 10px; background: rgba(33, 150, 243, 0.1); border-left: 3px solid #2196F3; border-radius: 3px;">
                            <div style="font-size: 12px; color: var(--text-quiet);"><strong>Hint provided:</strong> {hints_used}</div>
                            <div style="font-size: 12px; color: var(--text-quiet); margin-top: 3px;"><strong>Attempts:</strong> {attempts_count}</div>
                        </div>
                        <div style="padding: 10px; background: rgba(156, 39, 176, 0.1); border-left: 3px solid #9C27B0; border-radius: 3px; font-style: italic; color: var(--text-quiet); font-size: 12px;">
                            💡 <strong>Hint:</strong> {hint}
                        </div>
                    </div>
                </div>
                    """
                except Exception as e:
                    html += f"<p style='color: var(--text-error); padding: 10px; border: 1px solid var(--border-color); border-radius: 4px; margin: 10px 0;'>Error rendering question {idx}: {escape(str(e))}</p>"
                    continue
            
            html += '</div>'
            return mark_safe(html)
        except Exception as e:
            return mark_safe(f"<p style='color: var(--text-error);'>Error loading submission data: {escape(str(e))}</p>")


@admin.register(ColoringSubmission)
class ColoringSubmissionAdmin(ModelAdmin):
    """Admin interface for coloring submissions from students"""
    list_display = [
        "student_name",
        "reading_content_title",
        "assignment_code",
        "image_preview",
        "submitted_at",
    ]
    search_fields = [
        "student__user__username",
        "student__user__first_name",
        "reading_content__title",
        "assignment__code",
    ]
    list_filter = [
        "submitted_at",
        "reading_content__standard",
        "assignment__academic_year",
    ]
    readonly_fields = [
        "student",
        "reading_content",
        "assignment",
        "coloring_template_image_display",
        "submitted_coloring_image_display",
        "submitted_at",
    ]
    fields = [
        "student",
        "reading_content",
        "assignment",
        "coloring_template_image_display",
        "submitted_coloring_image_display",
        "submitted_at",
    ]
    list_select_related = [
        "student",
        "student__user",
        "reading_content",
        "assignment",
    ]
    date_hierarchy = "submitted_at"
    ordering = ["-submitted_at"]
    list_per_page = 20

    def has_add_permission(self, request):
        """Allow manual addition through admin interface"""
        return True

    def has_delete_permission(self, request, obj=None):
        """Allow deletion only for superusers"""
        return request.user.is_superuser

    @admin.display(description="Student", ordering="student__user__username")
    def student_name(self, obj):
        return f"{obj.student.user.username} ({obj.student.user.get_full_name()})"

    @admin.display(description="Reading Content", ordering="reading_content__title")
    def reading_content_title(self, obj):
        return obj.reading_content.title

    @admin.display(description="Assignment", ordering="assignment__code")
    def assignment_code(self, obj):
        return obj.assignment.code

    @admin.display(description="Preview")
    def image_preview(self, obj):
        """Display thumbnail in list view"""
        if obj.colored_image:
            return mark_safe(
                f'<img src="{obj.colored_image.url}" width="50" height="50" style="object-fit: contain; border-radius: 4px;" />'
            )
        return "-"

    @admin.display(description="Coloring Template Image")
    def coloring_template_image_display(self, obj):
        """Display coloring template image from ReadingContent"""
        if obj.reading_content.coloring_image_url:
            return mark_safe(
                f'<img src="{obj.reading_content.coloring_image_url.url}" width="400" height="400" style="object-fit: contain; border: 1px solid #ddd; border-radius: 4px; padding: 10px;" />'
            )
        return mark_safe("<p style='color: #999;'>No template image uploaded</p>")

    @admin.display(description="Submitted Coloring Image")
    def submitted_coloring_image_display(self, obj):
        """Display student's submitted colored image"""
        if obj.colored_image:
            return mark_safe(
                f'<img src="{obj.colored_image.url}" width="400" height="400" style="object-fit: contain; border: 1px solid #ddd; border-radius: 4px; padding: 10px;" />'
            )
        return mark_safe("<p style='color: #999;'>No image uploaded</p>")


@admin.register(Expert)
class ExpertAdmin(ModelAdmin):
    list_display = ["expert_name", "expert_details"]
    search_fields = ["expert_name"]


@admin.register(WordContentVoicemakerAudios)
class WordContentVoicemakerAudiosAdmin(admin.ModelAdmin):
    list_display = [
        "word",
        "voice_id",
        "language_code",
        "audio_player",
        "created",
        "clickable_path",
    ]

    def clean_filename(self, filename):
        """
        Clean filename by:
        1. Taking only first five words
        2. Replacing special characters with underscore
        3. Truncating if necessary
        """
        # Split into words and take first five
        words = filename.split()
        truncated_text = " ".join(words[:5])

        # Replace spaces, apostrophes, and other special characters with underscore
        clean_name = re.sub(r"[^\w\-]", "_", truncated_text)
        # Remove any duplicate underscores
        clean_name = re.sub(r"_+", "_", clean_name)
        # Remove leading/trailing underscores
        clean_name = clean_name.strip("_")
        return clean_name

    def clickable_path(self, obj):
        if obj.path:
            # Clean filename for download
            clean_filename = f"{self.clean_filename(obj.word)}.{obj.output_format}"

            # Create a download link with JavaScript to force the filename
            return mark_safe(
                f"""
                <a href="javascript:void(0)" onclick="downloadWithFileName('{obj.path}', '{clean_filename}')"
                class="button" style="text-decoration: none; padding: 5px 10px;
                background: var(--button-bg); color: var(--button-fg);
                border-radius: 4px;">Download</a>
                <script>
                    function downloadWithFileName(url, filename) {{
                        fetch(url)
                            .then(response => response.blob())
                            .then(blob => {{
                                const a = document.createElement('a');
                                a.href = window.URL.createObjectURL(blob);
                                a.download = filename;
                                document.body.appendChild(a);
                                a.click();
                                document.body.removeChild(a);
                                window.URL.revokeObjectURL(a.href);
                            }});
                    }}
                </script>
                """
            )
        return "-"

    clickable_path.short_description = "Download"
    clickable_path.allow_tags = True

    # list_filter = ['engine', 'voice_id', 'language_code', 'output_format']
    # search_fields = ['word']
    readonly_fields = ["audio_player", "path", "created", "modified"]
    fieldsets = (
        ("Word Information", {"fields": ("word", "path", "audio_player")}),
        (
            "Voice Settings",
            {"fields": ("engine", "voice_id", "language_code", "accent_code")},
        ),
        (
            "Output Settings",
            {"fields": ("output_format", "sample_rate", "master_settings")},
        ),
        (
            "Voice Modulation",
            {"fields": ("master_volume", "master_speed", "master_pitch")},
        ),
        ("Timestamps", {"fields": ("created", "modified")}),
    )

    change_list_template = "admin/voicemaker_bulk_generate.html"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "bulk_generate/",
                self.admin_site.admin_view(self.bulk_generate_view),
                name="bulk-generate-audio",
            ),
            path(
                "download_all/",
                self.admin_site.admin_view(self.download_all_view),
                name="download-all-audio",
            ),
        ]
        return custom_urls + urls

    def download_all_view(self, request):
        # Get all audio files
        audios = WordContentVoicemakerAudios.objects.all()

        # Create the list of dictionaries with URL and filename
        audio_data = [
            {
                "url": audio.path,
                "filename": f"{self.clean_filename(audio.word)}.{audio.output_format}",
            }
            for audio in audios
        ]

        import json

        context = {
            "audio_data": json.dumps(audio_data),  # Convert to JSON string
            **self.admin_site.each_context(request),
        }

        from django.shortcuts import render

        return render(request, "admin/download_all_audios.html", context)

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["show_download_all"] = True
        return super().changelist_view(request, extra_context)

    def bulk_generate_view(self, request):
        if request.method == "POST":
            words_text = request.POST.get("words", "")
            if not words_text:
                self.message_user(
                    request, "Please provide words separated by #", level=messages.ERROR
                )
                return self.changelist_view(request)

            # Get voice settings from form
            engine = request.POST.get("engine", "neural")
            voice_id = request.POST.get("voice_id", "proplus-PriyaSharma")
            language_code = request.POST.get("language_code", "en-IN")
            accent_code = request.POST.get("accent_code", "en-IN")
            output_format = request.POST.get("output_format", "mp3")
            sample_rate = request.POST.get("sample_rate", "48000")
            master_settings = request.POST.get("master_settings", "advanced_v1")
            master_volume = request.POST.get("master_volume", "0")
            master_speed = request.POST.get("master_speed", "-50")
            master_pitch = request.POST.get("master_pitch", "0")

            words = [word.strip() for word in words_text.split("#") if word.strip()]
            success_count = 0
            error_count = 0

            for word in words:
                try:
                    # Generate a unique identifier for this request
                    unique_suffix = (
                        datetime.now().strftime("%Y%m%d%H%M%S") + str(uuid.uuid4())[:8]
                    )

                    # Check if word already exists
                    if WordContentVoicemakerAudios.objects.filter(word=word).exists():
                        continue
                    # Clean the filename for CustomFileName
                    clean_filename = self.clean_filename(word)
                    # Call Voicemaker API
                    headers = {
                        "Authorization": f"Bearer {settings.VOICEMAKER_API_KEY}",
                        "Content-Type": "application/json",
                    }

                    payload = {
                        "Engine": engine,
                        "VoiceId": voice_id,
                        "LanguageCode": language_code,
                        "AccentCode": accent_code,
                        "Text": word,
                        "OutputFormat": output_format,
                        "CustomFileName": f"{clean_filename}_{unique_suffix}",  # Make filename unique
                        "SampleRate": sample_rate,
                        "Effect": "default",
                        "MasterSettings": master_settings,
                        "MasterVolume": master_volume,
                        "MasterSpeed": master_speed,
                        "MasterPitch": master_pitch,
                    }

                    retry_strategy = Retry(
                        total=3,  # number of retries
                        backoff_factor=1,  # wait 1, 2, 4 seconds between retries
                        status_forcelist=[
                            429,
                            500,
                            502,
                            503,
                            504,
                        ],  # status codes to retry on
                    )
                    adapter = HTTPAdapter(max_retries=retry_strategy)
                    session = requests.Session()
                    session.mount("https://", adapter)

                    response = requests.post(
                        "https://developer.voicemaker.in/voice/api",
                        headers=headers,
                        json=payload,
                        timeout=30,
                    )

                    if response.status_code == 200:
                        result = response.json()
                        if result.get("success"):
                            # Save to database with all settings
                            WordContentVoicemakerAudios.objects.create(
                                word=word,
                                path=result["path"],
                                engine=engine,
                                voice_id=voice_id,
                                language_code=language_code,
                                accent_code=accent_code,
                                output_format=output_format,
                                sample_rate=sample_rate,
                                master_settings=master_settings,
                                master_volume=int(master_volume),
                                master_speed=int(master_speed),
                                master_pitch=int(master_pitch),
                            )
                            success_count += 1
                        else:
                            error_count += 1
                            self.message_user(
                                request,
                                f"API Error for word '{word}': {result.get('message', 'Unknown error')}",
                                level=messages.ERROR,
                            )
                    else:
                        error_count += 1
                        self.message_user(
                            request,
                            f"HTTP {response.status_code} error for word '{word}'",
                            level=messages.ERROR,
                        )

                except Exception as e:
                    error_count += 1
                    self.message_user(
                        request,
                        f"Error processing word '{word}': {str(e)}",
                        level=messages.ERROR,
                    )

            if success_count > 0:
                self.message_user(
                    request,
                    f"Successfully generated {success_count} audio files. {error_count} errors occurred.",
                    level=messages.SUCCESS if error_count == 0 else messages.WARNING,
                )
            else:
                self.message_user(
                    request,
                    f"Failed to generate audio files. {error_count} errors occurred.",
                    level=messages.ERROR,
                )

        return self.changelist_view(request)


@admin.register(PartsOfSpeechDetail)
class PartsOfSpeechDetailAdmin(admin.ModelAdmin):

    list_display = (
        "part_of_speech_type",
        "get_type_display",
        "is_active",
        "has_media",
        "created",
    )
    
    list_filter = ("is_active", "part_of_speech_type", "created")
    
    search_fields = ("part_of_speech_type", "definition", "usage", "examples")
    
    fieldsets = (
        (
            _("Part of Speech Information"),
            {
                "fields": ("part_of_speech_type",),
                "description": _("Select the grammatical category."),
            },
        ),
        (
            _("Content"),
            {
                "fields": ("definition", "usage", "examples", "easy_trick"),
                "classes": ("wide",),
            },
        ),
        (
            _("Media"),
            {
                "fields": ("media",),
                "classes": ("collapse",),
            },
        ),
        (
            _("Status"),
            {
                "fields": ("is_active",),
            },
        ),
    )
    
    readonly_fields = ("created", "modified")
    
    def get_type_display(self, obj):
        """Display the human-readable form of part of speech type."""
        return obj.get_part_of_speech_type_display()
    
    get_type_display.short_description = _("Display Name")
    
    def has_media(self, obj):
        """Check if media file is attached."""
        return bool(obj.media)
    
    has_media.boolean = True
    has_media.short_description = _("Has Media")


@admin.register(UserReadingProgress)
class UserReadingProgressAdmin(admin.ModelAdmin):
    """Admin interface for per-user reading progress tracking"""
    list_display = [
        "student_name",
        "reading_content_title",
        "assignment_code",
        "quiz_status",
        "coloring_status",
        "quiz_submitted_at",
        "coloring_submitted_at",
    ]
    
    search_fields = [
        "user__user__username",
        "user__user__first_name",
        "user__user__last_name",
        "reading_content__title",
        "assignment__code",
    ]
    
    list_filter = [
        "quiz_status",
        "coloring_status",
        "quiz_submitted_at",
        "coloring_submitted_at",
        "assignment__academic_year",
        "reading_content__standard",
        "created",
    ]
    
    readonly_fields = [
        "user",
        "assignment",
        "reading_content",
        "quiz_submission_data_display",
        "coloring_submission_data_display",
        "created",
        "modified",
    ]
    
    fieldsets = (
        (
            _("Student & Assignment Info"),
            {
                "fields": ("user", "assignment", "reading_content"),
            },
        ),
        (
            _("Quiz Progress"),
            {
                "fields": ("quiz_status", "quiz_submitted_at", "quiz_submission_data_display"),
            },
        ),
        (
            _("Coloring Progress"),
            {
                "fields": ("coloring_status", "coloring_submitted_at", "coloring_submission_data_display"),
            },
        ),
        (
            _("Metadata"),
            {
                "fields": ("created", "modified"),
                "classes": ("collapse",),
            },
        ),
    )
    
    list_select_related = [
        "user",
        "user__user",
        "assignment",
        "reading_content",
    ]
    
    date_hierarchy = "created"
    ordering = ["-created"]
    list_per_page = 25

    @admin.display(description="Student")
    def student_name(self, obj):
        """Display student name"""
        return f"{obj.user.user.username} ({obj.user.user.get_full_name()})"

    @admin.display(description="Reading Content")
    def reading_content_title(self, obj):
        """Display reading content title"""
        return obj.reading_content.title

    @admin.display(description="Assignment")
    def assignment_code(self, obj):
        """Display assignment code"""
        return obj.assignment.code

    @admin.display(description="Quiz Submission Data")
    def quiz_submission_data_display(self, obj):
        """Display quiz submission data as formatted JSON"""
        if not obj.quiz_submission_data:
            return mark_safe("<p style='color: #999;'>No quiz submission data</p>")
        
        import json
        try:
            formatted_json = json.dumps(obj.quiz_submission_data, indent=2)
            return mark_safe(f"<pre style='background: #f5f5f5; padding: 10px; border-radius: 4px; max-height: 400px; overflow-y: auto;'>{formatted_json}</pre>")
        except Exception as e:
            return mark_safe(f"<p style='color: #d9534f;'>Error displaying data: {str(e)}</p>")

    @admin.display(description="Coloring Submission Data")
    def coloring_submission_data_display(self, obj):
        """Display coloring submission data as formatted JSON"""
        if not obj.coloring_submission_data:
            return mark_safe("<p style='color: #999;'>No coloring submission data</p>")
        
        import json
        try:
            formatted_json = json.dumps(obj.coloring_submission_data, indent=2)
            return mark_safe(f"<pre style='background: #f5f5f5; padding: 10px; border-radius: 4px; max-height: 400px; overflow-y: auto;'>{formatted_json}</pre>")
        except Exception as e:
            return mark_safe(f"<p style='color: #d9534f;'>Error displaying data: {str(e)}</p>")

    def has_add_permission(self, request):
        """Allow manual addition for testing and admin management"""
        return True

    def has_change_permission(self, request, obj=None):
        """Allow editing for staff and superusers"""
        return request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        """Allow deletion only for superusers"""
        return request.user.is_superuser


# admin.py
from django.contrib import admin
from .models import HelpfulFeedback


@admin.register(HelpfulFeedback)
class HelpfulFeedbackAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "target_object",
        "is_helpful",
        "created_at",
    )

    list_filter = (
        "is_helpful",
        "created_at",
    )

    search_fields = (
        "user__username",
        "reading_content__title",
        "meaning_mapping__meaning__word_phrase",
    )

    readonly_fields = ("created_at",)

    def target_object(self, obj):
        if obj.reading_content:
            return f"ReadingContent: {obj.reading_content.title}"
        return f"Meaning: {obj.meaning_mapping.meaning.word_phrase}"

    target_object.short_description = "Target"
    list_select_related = ("user", "reading_content", "meaning_mapping")


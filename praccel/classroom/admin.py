from django.contrib import admin
from django.utils.safestring import mark_safe
from django.core.exceptions import ValidationError
from django.shortcuts import render
from django.utils.html import format_html
from django.db.models import Prefetch
from nested_admin import NestedStackedInline, NestedTabularInline, NestedModelAdmin

from .models import (
    ClassroomSession,
    ClassroomVideo,
    SessionStudentSubmissionMap,
    DrawingActivity,
    GameSession,
    GamePlayerResult,
    HubGameSession,
    DrawingAnimation,
    GameVehicle,
    VehicleVariant,
)


@admin.register(ClassroomSession)
class ClassroomSessionAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "section",
        "standard",
        "teacher",
        "type",
        "textbook_chapter",
        "textbook",
        "story",
        "start_time",
        "end_time",
        "is_active",
    )
    search_fields = (
        "title",
        "teacher__user__username",
        "section__name",
        "standard__name",
        "textbook__name",
        "textbook_chapter__title",
        "story__title",
    )
    list_filter = ("type", "standard", "teacher", "is_active", "start_time")
    autocomplete_fields = (
        "section",
        "standard",
        "teacher",
        "textbook_chapter",
        "textbook",
        "story",
    )
    ordering = ("-start_time",)

    fieldsets = (
        (None, {"fields": ("title", "section", "standard", "teacher", "type")}),
        (
            "Content Links",
            {
                "fields": ("textbook", "textbook_chapter", "story"),
                "classes": ("collapse",),
            },
        ),
        (
            "Session Timing",
            {
                "fields": ("start_time", "end_time", "is_active"),
            },
        ),
        (
            "Metadata",
            {
                "fields": ("created_at",),
            },
        ),
    )
    readonly_fields = ("created_at",)


@admin.register(SessionStudentSubmissionMap)
class SessionStudentSubmissionMapAdmin(admin.ModelAdmin):
    list_display = [
        "session",
        "student",
        "is_submitted",
        "get_reading_content",
        "score",
        "submitted_at",
        "recording_preview",
    ]

    list_filter = ["is_submitted", "session", "score"]
    search_fields = ["session__title", "student__user__username"]

    readonly_fields = [
        "session",
        "student",
        "is_submitted",
        "score",
        "submitted_at",
        "recording_preview",
        "mistaken_words",
        "get_reading_content",
        "duration",
    ]

    list_per_page = 10
    list_select_related = [
        "session",
        "student",
        "student__user",
    ]  # Optimize foreign key joins
    list_prefetch_related = ["misspelled_words"]  # Optimize ManyToMany fields

    def get_reading_content(self, obj):
        return mark_safe(
            f"<b>{obj.reading_content.title}</b><br>{obj.reading_content.content[:100]}..."
        )  # Show more

    get_reading_content.short_description = "Reading Content"

    def get_object(self, request, object_id, from_field=None):
        """Optimize individual object retrieval"""
        queryset = self.get_queryset(request)
        model = queryset.model
        field = (
            model._meta.pk if from_field is None else model._meta.get_field(from_field)
        )
        try:
            object_id = field.to_python(object_id)
            return queryset.get(**{field.name: object_id})
        except (model.DoesNotExist, ValidationError, ValueError):
            return None

    def change_view(self, request, object_id, form_url="", extra_context=None):
        """Load the STT response only when explicitly needed"""
        self.fields = [f for f in self.readonly_fields if f != "stt_response"]

        # Add a button to view the STT response if needed
        if extra_context is None:
            extra_context = {}
        extra_context["show_stt_button"] = True

        return super().change_view(
            request, object_id, form_url, extra_context=extra_context
        )

    # Add a custom view to load STT response only when requested
    def get_urls(self):
        from django.urls import path

        urls = super().get_urls()
        custom_urls = [
            path(
                "<path:object_id>/stt/",
                self.admin_site.admin_view(self.stt_view),
                name="sessionstudentsubmissionmap_stt",
            ),
        ]
        return custom_urls + urls

    def stt_view(self, request, object_id):
        """Custom view to display just the STT response"""
        obj = self.get_queryset(request).select_related().get(pk=object_id)
        # Fetch the full object including stt_response
        full_obj = SessionStudentSubmissionMap.objects.get(pk=object_id)

        context = {
            "title": f"STT Response for {obj}",
            "stt_response": full_obj.stt_response,
            "opts": self.model._meta,
            "original": obj,
        }
        return render(request, "admin/stt_response.html", context)

    def get_queryset(self, request):
        """Optimize admin query performance"""
        return (
            super()
            .get_queryset(request)
            .defer("stt_response")  # Avoid loading large JSON data
            .select_related(
                "session", "student", "student__user"
            )  # Optimize ForeignKey joins
            .prefetch_related("misspelled_words")  # Optimize ManyToMany relationship
        )

    def recording_preview(self, obj):
        """Avoid slow storage requests when rendering the admin page."""
        if obj.submission_file:
            return mark_safe(
                f"<audio controls><source src='{obj.submission_file.url}' type='audio/mpeg'></audio>"
            )
        return "No Recording"

    # def mistaken_words_preview(self, obj):
    #     """Optimize ManyToMany display by limiting the number of words shown."""
    #     words = obj.mistaken_words.all()[:5]  # Limit displayed words
    #     return ", ".join(word.word_content.word for word in words) if words else "None"

    recording_preview.short_description = "Recording"
    # mistaken_words_preview.short_description = "Mistaken Words"

    class Media:
        css = {"all": ("css/nowrap.css",)}


@admin.register(ClassroomVideo)
class ClassroomVideoAdmin(admin.ModelAdmin):
    list_display = ("order", "title", "is_active", "created_at")
    list_display_links = ("title",)
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("title", "description")
    ordering = ("order",)


# ========================================================================
# DRAWING ACTIVITY AND GAME SESSION ADMIN CLASSES
# ========================================================================


@admin.register(DrawingActivity)
class DrawingActivityAdmin(admin.ModelAdmin):
    """Admin interface for drawing activity records."""
    list_display = (
        "shape_name",
        "level",
        "accuracy_score",
        "time_spent_seconds",
        "teacher",
        "session",
        "completed_at",
    )
    list_filter = (
        "level",
        "completed_at",
        "teacher",
        "accuracy_score",
    )
    search_fields = (
        "shape_name",
        "teacher__user__username",
        "session__title",
    )
    readonly_fields = (
        "id",
        "completed_at",
    )
    fieldsets = (
        (
            None,
            {
                "fields": ("session", "teacher", "level", "shape_name"),
            },
        ),
        (
            "Performance Metrics",
            {
                "fields": ("accuracy_score", "time_spent_seconds"),
            },
        ),
        (
            "Metadata",
            {
                "fields": ("completed_at",),
                "classes": ("collapse",),
            },
        ),
    )
    autocomplete_fields = ("session", "teacher")
    ordering = ("-completed_at",)
    date_hierarchy = "completed_at"
    list_per_page = 50


class GamePlayerResultInline(admin.TabularInline):
    """Inline admin for game player results."""
    model = GamePlayerResult
    extra = 1  # Allow adding one new player result by default
    fields = ("player_name", "rank", "correct_answers", "wrong_answers", "finish_time_seconds")
    
    def has_delete_permission(self, request, obj=None):
        return True  # Allow deletion during editing


@admin.register(GameSession)
class GameSessionAdmin(admin.ModelAdmin):
    """Admin interface for game session records."""
    list_display = (
        "get_operation_mode_display",
        "level",
        "number_of_players",
        "total_game_time_seconds",
        "teacher",
        "session",
        "completed_at",
    )
    list_filter = (
        "operation_mode",
        "level",
        "completed_at",
        "teacher",
        "number_of_players",
    )
    search_fields = (
        "teacher__user__username",
        "session__title",
    )
    readonly_fields = (
        "id",
        "completed_at",
    )
    fieldsets = (
        (
            None,
            {
                "fields": ("session", "teacher", "operation_mode", "level"),
            },
        ),
        (
            "Game Statistics",
            {
                "fields": ("number_of_players", "total_game_time_seconds"),
            },
        ),
        (
            "Session Dates",
            {
                "fields": ("session_start_date", "session_end_date"),
            },
        ),
        (
            "Metadata",
            {
                "fields": ("completed_at",),
                "classes": ("collapse",),
            },
        ),
    )
    autocomplete_fields = ("session", "teacher")
    inlines = [GamePlayerResultInline]
    ordering = ("-completed_at",)
    date_hierarchy = "completed_at"
    list_per_page = 50
    
    def get_operation_mode_display(self, obj):
        return obj.get_operation_mode_display()
    get_operation_mode_display.short_description = "Operation Mode"
    get_operation_mode_display.admin_order_field = "operation_mode"


@admin.register(GamePlayerResult)
class GamePlayerResultAdmin(admin.ModelAdmin):
    """Admin interface for individual game player results."""
    list_display = (
        "player_name",
        "rank",
        "correct_answers",
        "wrong_answers",
        "finish_time_seconds",
        "get_game_session",
        "get_teacher",
    )
    list_filter = (
        "rank",
        "game_session__teacher",
        "game_session__completed_at",
    )
    search_fields = (
        "player_name",
        "game_session__teacher__user__username",
    )
    readonly_fields = (
        "id",
    )
    fieldsets = (
        (
            None,
            {
                "fields": ("game_session", "player_name", "rank"),
            },
        ),
        (
            "Performance",
            {
                "fields": ("correct_answers", "wrong_answers", "finish_time_seconds"),
            },
        ),
    )
    autocomplete_fields = ("game_session",)
    ordering = ("game_session", "rank")
    list_per_page = 100
    
    def has_add_permission(self, request):
        return False  # Prevent direct addition - results added via game session
    
    def has_delete_permission(self, request, obj=None):
        return False  # Prevent deletion of results
    
    def get_game_session(self, obj):
        return f"{obj.game_session.session.title} (Level {obj.game_session.level})"
    get_game_session.short_description = "Game Session"
    get_game_session.admin_order_field = "game_session"
    
    def get_teacher(self, obj):
        return obj.game_session.teacher.user.username
    get_teacher.short_description = "Teacher"
    get_teacher.admin_order_field = "game_session__teacher"


# ========================================================================
# HUB GAME SESSION ADMIN CLASS
# ========================================================================


@admin.register(HubGameSession)
class HubGameSessionAdmin(admin.ModelAdmin):
    """Admin interface for Hub Game Session (Classroom Hub gaming feature)."""
    
    list_display = (
        "id",
        "teacher",
        "section",
        "standard",
        "game_mode",
        "difficulty_display",
        "status",
        "get_num_participants",
        "format_duration",
        "start_time",
    )
    
    list_filter = (
        "status",
        "game_mode",
        "difficulty",
        "teacher",
        "section",
        "start_time",
    )
    
    search_fields = (
        "teacher__user__name",
        "standard",
        "section__name",
        "id",
    )
    
    autocomplete_fields = ("teacher", "section")
    
    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "start_time",
        "get_num_participants",
        "format_participants_json",
        "format_session_data_json",
    )
    
    fieldsets = (
        (
            "Session Information",
            {
                "fields": ("id", "teacher", "section", "standard"),
            },
        ),
        (
            "Game Settings",
            {
                "fields": ("game_mode", "difficulty", "status"),
            },
        ),
        (
            "Timing",
            {
                "fields": ("start_time", "end_time", "total_duration"),
            },
        ),
        (
            "Session Data",
            {
                "fields": ("format_participants_json", "format_session_data_json"),
                "classes": ("collapse",),
                "description": "JSON data for participants and session rounds/results",
            },
        ),
        (
            "Audit Information",
            {
                "fields": ("created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )
    
    ordering = ("-start_time",)
    date_hierarchy = "start_time"
    list_per_page = 50
    
    actions = (
        "mark_as_completed",
        "mark_as_abandoned",
    )
    
    def difficulty_display(self, obj):
        """Display difficulty level with stars."""
        stars = "⭐" * obj.difficulty
        return f"{obj.difficulty} {stars}"
    difficulty_display.short_description = "Difficulty"
    difficulty_display.admin_order_field = "difficulty"
    
    def get_num_participants(self, obj):
        """Get actual count from participants array."""
        if isinstance(obj.participants, list):
            return len(obj.participants)
        return 0
    get_num_participants.short_description = "Participants"
    get_num_participants.admin_order_field = "participants"
    
    def format_duration(self, obj):
        """Convert seconds to readable format (e.g., 5m 30s)."""
        if not obj.total_duration:
            return "—"
        total_seconds = obj.total_duration
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        return f"{minutes}m {seconds}s"
    format_duration.short_description = "Duration"
    format_duration.admin_order_field = "total_duration"
    
    def format_participants_json(self, obj):
        """Display participants JSON in formatted way."""
        import json
        if obj.participants:
            return format_html(
                "<code style='font-family: monospace; white-space: pre-wrap; word-break: break-word;'>{}</code>",
                json.dumps(obj.participants, indent=2)
            )
        return "No participants"
    format_participants_json.short_description = "Participants (JSON)"
    
    def format_session_data_json(self, obj):
        """Display session data JSON in formatted way."""
        import json
        if obj.session_data:
            return format_html(
                "<code style='font-family: monospace; white-space: pre-wrap; word-break: break-word;'>{}</code>",
                json.dumps(obj.session_data, indent=2)
            )
        return "No session data"
    format_session_data_json.short_description = "Session Data (JSON)"
    
    def mark_as_completed(self, request, queryset):
        """Bulk action to mark sessions as completed."""
        count = queryset.update(status="completed")
        self.message_user(request, f"{count} session(s) marked as completed.")
    mark_as_completed.short_description = "Mark selected sessions as completed"
    
    def mark_as_abandoned(self, request, queryset):
        """Bulk action to mark sessions as abandoned."""
        count = queryset.update(status="abandoned")
        self.message_user(request, f"{count} session(s) marked as abandoned.")
    mark_as_abandoned.short_description = "Mark selected sessions as abandoned"
    
    def get_readonly_fields(self, request, obj=None):
        """Make certain fields readonly based on state."""
        readonly = list(self.readonly_fields)
        if obj:  # Editing existing object
            # Make core fields readonly once created
            readonly.extend(["teacher", "section", "standard", "game_mode", "difficulty"])
        return readonly


@admin.register(DrawingAnimation)
class DrawingAnimationAdmin(admin.ModelAdmin):
    """Admin interface for managing drawing animation variants."""
    
    list_display = [
        "shape_key",
        "variant_name",
        "animation_type",
        "get_active_status",
        "min_score",
        "max_score",
        "sequence_order",
        "asset_duration_seconds",
        "created_at",
    ]
    
    list_filter = [
        "is_active",
        "animation_type",
        "shape_key",
        "created_at",
    ]
    
    search_fields = ["shape_key", "variant_name", "asset_url"]
    
    fieldsets = (
        (
            "Shape Configuration",
            {
                "fields": ("shape_key", "variant_name"),
            },
        ),
        (
            "Animation Asset",
            {
                "fields": ("animation_type", "asset_url", "asset_duration_seconds"),
            },
        ),
        (
            "Activation & Scoring",
            {
                "fields": ("is_active", "min_score", "max_score"),
            },
        ),
        (
            "Ordering",
            {
                "fields": ("sequence_order",),
            },
        ),
        (
            "Metadata",
            {
                "fields": ("created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )
    
    readonly_fields = ["created_at", "updated_at"]
    ordering = ["shape_key", "sequence_order"]
    
    def get_active_status(self, obj):
        """Display active status with color coding."""
        if obj.is_active:
            return format_html(
                '<span style="color: green; font-weight: bold;">✓ Active</span>'
            )
        return format_html(
            '<span style="color: red; font-weight: bold;">✗ Inactive</span>'
        )
    
    get_active_status.short_description = "Status"
    
    def formfield_for_dbfield(self, db_field, **kwargs):
        """Customize form field rendering."""
        formfield = super().formfield_for_dbfield(db_field, **kwargs)
        if db_field.name == "asset_url":
            formfield.widget.attrs["placeholder"] = "https://cdn.example.com/animations/shape.mp4"
        return formfield
    
    actions = ["activate_animations", "deactivate_animations"]
    
    def activate_animations(self, request, queryset):
        """Bulk action to activate selected animations."""
        count = queryset.update(is_active=True)
        self.message_user(
            request,
            f"{count} animation(s) have been activated.",
        )
    
    activate_animations.short_description = "Activate selected animations"
    
    def deactivate_animations(self, request, queryset):
        """Bulk action to deactivate selected animations."""
        count = queryset.update(is_active=False)
        self.message_user(
            request,
            f"{count} animation(s) have been deactivated.",
        )
    
    deactivate_animations.short_description = "Deactivate selected animations"


# ============================================================================
# GAME ASSETS ADMIN CLASSES
# ============================================================================


class VehicleVariantInline(admin.TabularInline):
    """Inline admin for editing vehicle variants within the vehicle admin."""
    
    model = VehicleVariant
    extra = 1
    fields = ["variant_name", "image_url", "thumbnail_url", "is_active"]
    ordering = ["variant_name"]


@admin.register(GameVehicle)
class GameVehicleAdmin(admin.ModelAdmin):
    """Admin interface for game vehicles."""
    
    list_display = [
        "display_name",
        "get_operation_mode_display",
        "base_rotation",
        "variant_count",
        "is_active",
        "created_at",
    ]
    list_filter = ["operation_mode", "is_active", "created_at"]
    search_fields = ["display_name", "operation_mode"]
    
    inlines = [VehicleVariantInline]
    
    fieldsets = (
        (
            "Basic Information",
            {
                "fields": ("operation_mode", "display_name", "base_rotation"),
            },
        ),
        (
            "Activation",
            {
                "fields": ("is_active",),
            },
        ),
        (
            "Timestamps",
            {
                "fields": ("created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )
    
    readonly_fields = ["id", "created_at", "updated_at"]
    
    def variant_count(self, obj):
        """Display the number of variants for this vehicle."""
        return obj.variants.count()
    
    variant_count.short_description = "Active Variants"
    
    actions = ["activate_vehicles", "deactivate_vehicles"]
    
    def activate_vehicles(self, request, queryset):
        """Bulk action to activate selected vehicles."""
        count = queryset.update(is_active=True)
        self.message_user(
            request,
            f"{count} vehicle(s) have been activated.",
        )
    
    activate_vehicles.short_description = "Activate selected vehicles"
    
    def deactivate_vehicles(self, request, queryset):
        """Bulk action to deactivate selected vehicles."""
        count = queryset.update(is_active=False)
        self.message_user(
            request,
            f"{count} vehicle(s) have been deactivated.",
        )
    
    deactivate_vehicles.short_description = "Deactivate selected vehicles"


@admin.register(VehicleVariant)
class VehicleVariantAdmin(admin.ModelAdmin):
    """Admin interface for individual vehicle variants."""
    
    list_display = [
        "variant_name",
        "get_vehicle_display",
        "get_vehicle_mode",
        "is_active",
        "created_at",
    ]
    list_filter = ["vehicle__operation_mode", "is_active", "created_at"]
    search_fields = ["variant_name", "vehicle__display_name"]
    
    fieldsets = (
        (
            "Association",
            {
                "fields": ("vehicle",),
            },
        ),
        (
            "Variant Details",
            {
                "fields": ("variant_name",),
            },
        ),
        (
            "Assets",
            {
                "fields": ("image_url", "thumbnail_url"),
            },
        ),
        (
            "Status",
            {
                "fields": ("is_active",),
            },
        ),
        (
            "Timestamps",
            {
                "fields": ("created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )
    
    readonly_fields = ["id", "created_at", "updated_at"]
    
    def get_vehicle_display(self, obj):
        """Display vehicle name."""
        return obj.vehicle.display_name
    
    get_vehicle_display.short_description = "Vehicle"
    
    def get_vehicle_mode(self, obj):
        """Display vehicle operation mode."""
        return obj.vehicle.get_operation_mode_display()
    
    get_vehicle_mode.short_description = "Mode"
    
    actions = ["activate_variants", "deactivate_variants"]
    
    def activate_variants(self, request, queryset):
        """Bulk action to activate selected variants."""
        count = queryset.update(is_active=True)
        self.message_user(
            request,
            f"{count} variant(s) have been activated.",
        )
    
    activate_variants.short_description = "Activate selected variants"
    
    def deactivate_variants(self, request, queryset):
        """Bulk action to deactivate selected variants."""
        count = queryset.update(is_active=False)
        self.message_user(
            request,
            f"{count} variant(s) have been deactivated.",
        )
    
    deactivate_variants.short_description = "Deactivate selected variants"

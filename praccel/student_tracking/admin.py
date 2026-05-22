import json

from django.contrib import admin
from django.db.models import Case, CharField, Count, Max, Q, Value, When
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import ExtractHour, ExtractWeekDay, TruncDate

from .models import StudentActivity


# Helper function to reduce repetition when organizing platform data
def organize_platform_data(queryset, group_by_field, labels, label_map=None):
    """
    Groups a queryset by a given field and platform, organizing it for Chart.js.
    """
    organized_data = {
        "labels": [label_map.get(l, l) for l in labels] if label_map else labels,
        "website": [0] * len(labels),
        "mobile": [0] * len(labels),
    }

    data = queryset.values(group_by_field, "platform").annotate(count=Count("id"))

    label_to_index = {label: i for i, label in enumerate(labels)}

    for item in data:
        idx = label_to_index.get(item[group_by_field])
        if idx is not None:
            if item["platform"] == "web":
                organized_data["website"][idx] = item["count"]
            elif item["platform"] == "app":
                organized_data["mobile"][idx] = item["count"]

    return organized_data


@admin.register(StudentActivity)
class StudentActivityAdmin(admin.ModelAdmin):
    # ... (your existing model admin setup is good) ...
    autocomplete_fields = ("user",)
    list_display = (
        "username",
        "platform",
        "feature",
        "event_type",
        "timestamp",
        "short_details",
    )
    list_display_links = ("username", "event_type")
    list_filter = ("event_type", "platform", "feature", "timestamp")
    search_fields = ("user__username", "event_type", "details")
    ordering = ("-timestamp",)
    date_hierarchy = "timestamp"
    list_select_related = ("user", "feature")
    # Use raw_id_fields OR autocomplete_fields, not both for the same field.
    # Autocomplete is generally more user-friendly.
    raw_id_fields = ("feature",)

    change_list_template = "admin/student_tracking/studentactivity_changelist.html"

    # ... (your custom methods 'username' and 'short_details' are fine) ...
    def username(self, obj):
        return obj.user.username

    username.admin_order_field = "user"
    username.short_description = "Username"

    def short_details(self, obj):
        if obj.details:
            return str(obj.details)[:50]
        return ""

    short_details.short_description = "Details"

    def changelist_view(self, request, extra_context=None):
        # Call the original changelist_view to get the filtered queryset
        response = super().changelist_view(request, extra_context)

        # The filtered queryset is in response.context_data['cl'].queryset
        try:
            qs = response.context_data["cl"].queryset
        except (AttributeError, KeyError):
            # Fallback if the context is not as expected
            return response

        # ===== SUMMARY STATISTICS =====
        summary = qs.aggregate(
            total_events=Count("id"),
            active_users=Count("user", distinct=True),
            total_passages=Count(Case(When(event_type="passage_view", then=1))),
            total_word_clicks=Count(Case(When(event_type="word_audio_play", then=1))),
            website_events=Count(Case(When(platform="web", then=1))),
            mobile_events=Count(Case(When(platform="app", then=1))),
            website_users=Count("user", distinct=True, filter=Q(platform="web")),
            mobile_users=Count("user", distinct=True, filter=Q(platform="app")),
        )

        # ===== 1. EVENTS BY TYPE & PLATFORM =====
        event_platform_data = (
            qs.values("event_type", "platform")
            .annotate(count=Count("id"))
            .order_by("event_type")
        )

        # Organize data for grouped bar chart
        event_types = sorted(list(qs.values_list("event_type", flat=True).distinct()))
        event_platform_organized = {"labels": event_types, "website": [], "mobile": []}

        event_map = {
            (d["event_type"], d["platform"]): d["count"] for d in event_platform_data
        }
        for et in event_types:
            event_platform_organized["website"].append(event_map.get((et, "web"), 0))
            event_platform_organized["mobile"].append(event_map.get((et, "app"), 0))

        # ===== 2. DAILY ACTIVITY BY PLATFORM =====
        daily_data = (
            qs.annotate(day=TruncDate("timestamp"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")
        )
        all_days = [item["day"] for item in daily_data]
        daily_platform_organized = organize_platform_data(
            qs.annotate(day=TruncDate("timestamp")), "day", all_days
        )
        # Ensure labels are strings for JSON serialization
        daily_platform_organized["labels"] = [
            d.strftime("%Y-%m-%d") for d in daily_platform_organized["labels"]
        ]

        # ===== 3. TOP 10 ACTIVE USERS (OVERALL, WEB, APP) =====
        def get_top_users(queryset):
            return (
                queryset.values("user__username")
                .annotate(count=Count("id"))
                .order_by("-count")[:10]
            )

        user_data = get_top_users(qs)
        website_users_data = get_top_users(qs.filter(platform="web"))
        mobile_users_data = get_top_users(qs.filter(platform="app"))

        # ===== 4. MOST CLICKED WORDS (OVERALL, WEB, APP) =====
        def get_top_words(queryset):
            return (
                queryset.filter(
                    event_type="word_audio_play", details__word__isnull=False
                )
                .annotate(word=KeyTextTransform("word", "details"))
                .values("word")
                .annotate(count=Count("id"))
                .order_by("-count")[:15]
            )

        sorted_words = get_top_words(qs)
        sorted_words_website = get_top_words(qs.filter(platform="web"))
        sorted_words_mobile = get_top_words(qs.filter(platform="app"))

        # ===== 5. PASSAGE ENGAGEMENT (OPTIMIZED) =====
        passage_events = qs.filter(event_type__in=["passage_view", "word_audio_play"])
        sorted_passages = (
            passage_events.annotate(
                passage_id=Case(
                    When(
                        details__passage_id__isnull=False,
                        then=KeyTextTransform("passage_id", "details"),
                    ),
                    default=KeyTextTransform("passage", "details"),
                    output_field=CharField(),
                )
            )
            .filter(passage_id__isnull=False)
            .values("passage_id")
            .annotate(
                views=Count(Case(When(event_type="passage_view", then=1))),
                clicks=Count(Case(When(event_type="word_audio_play", then=1))),
            )
            .order_by("-views", "-clicks")[:20]
        )

        # ===== 6. HOURLY ACTIVITY BY PLATFORM =====
        hourly_platform_organized = organize_platform_data(
            qs.annotate(hour=ExtractHour("timestamp")),
            "hour",
            list(range(24)),
            label_map={h: f"{h:02d}:00" for h in range(24)},
        )

        # ===== 7. DAY OF WEEK BY PLATFORM =====
        weekday_names = [
            "Sunday",
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
        ]
        weekday_platform_organized = organize_platform_data(
            qs.annotate(weekday=ExtractWeekDay("timestamp")),
            "weekday",
            list(range(1, 8)),
            label_map={i + 1: name for i, name in enumerate(weekday_names)},
        )

        # ===== 8. PASSAGE -> WORD CLICK DETAILS (OPTIMIZED) =====
        passage_word_details = (
            qs.filter(event_type="word_audio_play")
            .annotate(
                passage=KeyTextTransform("passage", "details"),
                word=KeyTextTransform("word", "details"),
            )
            .filter(passage__isnull=False, word__isnull=False)
            .values("passage", "word")
            .annotate(
                clicks=Count("id"),
                unique_users=Count("user", distinct=True),
                last_clicked=Max("timestamp"),
                website_clicks=Count(Case(When(platform="web", then=1))),
                mobile_clicks=Count(Case(When(platform="app", then=1))),
            )
            .order_by("-clicks")[:50]
        )

        # Prepare data for JSON
        passage_word_list = [
            {**item, "last_clicked": item["last_clicked"].strftime("%Y-%m-%d %H:%M")}
            for item in passage_word_details
        ]

        # ===== PREPARE CHART DATA =====
        def format_chart_data(queryset, label_key, count_key):
            return {
                "labels": [item[label_key] for item in queryset],
                "counts": [item[count_key] for item in queryset],
            }

        chart_data = {
            "event_platform": event_platform_organized,
            "daily_platform": daily_platform_organized,
            "users": format_chart_data(user_data, "user__username", "count"),
            "users_website": format_chart_data(
                website_users_data, "user__username", "count"
            ),
            "users_mobile": format_chart_data(
                mobile_users_data, "user__username", "count"
            ),
            "words": format_chart_data(sorted_words, "word", "count"),
            "words_website": format_chart_data(sorted_words_website, "word", "count"),
            "words_mobile": format_chart_data(sorted_words_mobile, "word", "count"),
            "passages": {
                "labels": [str(p["passage_id"]) for p in sorted_passages],
                "views": [p["views"] for p in sorted_passages],
                "clicks": [p["clicks"] for p in sorted_passages],
            },
            "hourly_platform": hourly_platform_organized,
            "weekday_platform": weekday_platform_organized,
            "passage_word_details": passage_word_list,
        }

        extra_context = extra_context or {}
        extra_context.update(
            {
                "chart_data": json.dumps(chart_data),
                **summary,  # Unpack all summary stats
            }
        )

        # The original response object already has the correct template and context
        # We just need to update its context data
        if hasattr(response, "context_data"):
            response.context_data.update(extra_context)
            return response
        else:
            return super().changelist_view(request, extra_context=extra_context)

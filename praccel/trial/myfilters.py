from django.db.models import Case, When, Value, IntegerField
import django_filters
from praccel.assignment.models import WordContentAudios


class WordContentAudioFilter(django_filters.FilterSet):
    word = django_filters.CharFilter(method="filter_word")
    part_of_speech = django_filters.CharFilter(
        field_name="word_content__part_of_speech",
        lookup_expr="iexact"
    )
    expert_id = django_filters.NumberFilter(
        field_name="expert_id",
        lookup_expr="exact"
    )

    ordering = django_filters.OrderingFilter(
        fields=(
            ("word_content__word", "word"),
            ("id", "id"),
        )
    )

    class Meta:
        model = WordContentAudios
        fields = ["word", "part_of_speech", "expert_id"]

    def filter_word(self, queryset, name, value):
        if not value:
            return queryset

        # contain search
        queryset = queryset.filter(word_content__word__icontains=value)

        # annotate prefix priority
        queryset = queryset.annotate(
            prefix_priority=Case(
                When(word_content__word__istartswith=value, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )

        return queryset.order_by("prefix_priority", "word_content__word")

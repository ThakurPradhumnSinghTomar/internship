from django.conf import settings
from django.db import models


class HelpfulFeedback(models.Model):
    HELPFUL = True
    NOT_HELPFUL = False

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="helpful_feedbacks"
    )

    reading_content = models.ForeignKey(
        "assignment.ReadingContent",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="helpful_feedbacks"
    )

    meaning_mapping = models.ForeignKey(
        "assignment.ReadingContentMeaningMapping",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="helpful_feedbacks"
    )

    is_helpful = models.BooleanField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(reading_content__isnull=False, meaning_mapping__isnull=True)
                    | models.Q(reading_content__isnull=True, meaning_mapping__isnull=False)
                ),
                name="single_feedback_target"
            ),
            models.UniqueConstraint(
                fields=["user", "reading_content"],
                name="unique_user_readingcontent_feedback"
            ),
            models.UniqueConstraint(
                fields=["user", "meaning_mapping"],
                name="unique_user_meaning_feedback"
            ),
        ]

# Assuming you have a standard Django User model
from django.conf import settings
from django.db import models


class StudentActivity(models.Model):
    PLATFORM_CHOICES = (
        ("app", "Mobile App"),
        ("web", "Website"),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    # The type of event, e.g., 'word_click', 'passage_view'
    event_type = models.CharField(max_length=100, db_index=True)
    timestamp = models.DateTimeField(db_index=True)
    details = models.JSONField(null=True, blank=True)

    platform = models.CharField(
        max_length=10, choices=PLATFORM_CHOICES, default="web", db_index=True
    )
    # Link to SubscriptionFeature instead of a raw string
    feature = models.ForeignKey(
        "users.SubscriptionFeature",
        null=True,  # optional if some events are generic
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activities",
        db_index=True,
    )

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "Activity"
        verbose_name_plural = "Activities"

    def __str__(self):
        return f"{self.user.username} - {self.event_type} ({self.platform})"

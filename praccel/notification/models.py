# models.py
from django.conf import settings
from django.db import models


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    message = models.TextField()
    type = models.CharField(
        max_length=50,
        choices=[
            ("info", "Info"),
            ("reminder", "Reminder"),
            ("alert", "Alert"),
        ],
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    triggered_by = models.CharField(
        max_length=100, null=True, blank=True
    )  # e.g., 'passage_assignment'


class NotificationGroup(models.Model):
    name = models.CharField(max_length=100, unique=True)
    users = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="notification_groups")

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class NotificationLog(models.Model):
    title = models.CharField(max_length=255)
    body = models.TextField()
    group = models.ForeignKey(NotificationGroup, on_delete=models.CASCADE)

    sent_at = models.DateTimeField(auto_now_add=True)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)

    def __str__(self):
        return f"{self.title} -> {self.group.name}"


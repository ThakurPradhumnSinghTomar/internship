from django.contrib import admin
from .models import Notification, NotificationGroup, NotificationLog
from django_celery_results.models import TaskResult

# ------------------------------------------------
# 1. REMOVE Notification FROM ADMIN
# ------------------------------------------------
# If Notification was previously auto-registered, unregister it:
# try:
#     admin.site.unregister(Notification)
# except admin.sites.NotRegistered:
#     pass


# ------------------------------------------------
# 2. NotificationGroup Admin
# ------------------------------------------------
@admin.register(NotificationGroup)
class NotificationGroupAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "user_count", "created_at")
    search_fields = ("name",)
    filter_horizontal = ("users",)  # Nice UI for adding users

    def user_count(self, obj):
        return obj.users.count()
    user_count.short_description = "Users"


# ------------------------------------------------
# 3. NotificationLog Admin
# ------------------------------------------------
@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "group", "sent_by", "sent_at")
    list_filter = ("group", "sent_by", "sent_at")
    search_fields = ("title", "body", "group__name", "sent_by__username")
    readonly_fields = ("sent_at",)


# First remove the default admin
admin.site.unregister(TaskResult)

# Then register your custom one


@admin.register(TaskResult)
class TaskResultAdmin(admin.ModelAdmin):
    list_display = (
        "task_name",
        "status",
        "date_created",
        "date_done",
        "short_result",
    )
    list_filter = ("status", "task_name")
    search_fields = ("task_name", "result")

    def short_result(self, obj):
        if not obj.result:
            return "-"
        return str(obj.result)[:80]

    short_result.short_description = "Result (short)"

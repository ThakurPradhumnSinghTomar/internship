# notifications/urls.py
from django.urls import path

from . import views

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="notification-list"),
    path(
        "<int:id>/mark-read/",
        views.MarkNotificationReadView.as_view(),
        name="notification-mark-read",
    ),
    path(
        "mark-all-read/",
        views.MarkAllNotificationsReadView.as_view(),
        name="notifications-mark-all",
    ),
    path("groups/", views.NotificationGroupListCreateView.as_view(), name="group-list-create"),
    path("groups/<int:id>/", views.NotificationGroupDetailView.as_view(), name="group-detail"),
    path("groups/<int:group_id>/send/", views.SendGroupNotificationView.as_view(), name="send-group-notification"),
    path("groups/<int:group_id>/add-users/", views.AddUsersToGroupView.as_view(), name="group-add-users"),
    path("groups/<int:group_id>/remove-users/", views.RemoveUsersFromGroupView.as_view(), name="group-remove-users"),
    path("logs/", views.NotificationLogsView.as_view(), name="my-notification-logs"),

]

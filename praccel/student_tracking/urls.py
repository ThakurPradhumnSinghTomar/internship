from django.urls import path

from . import views

urlpatterns = [
    path("track-activity/", views.ActivityTrackerView.as_view(), name="track-activity"),
    path("show-activity/", views.ShowActivity.as_view(), name="show-activity"),
]

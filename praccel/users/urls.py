# praccel/users/urls.py
from django.urls import path

from praccel.users.views import (
    fetch_youtube_links,
    get_teacher_students,
    user_detail_view,
    user_redirect_view,
    user_update_view,
)

app_name = "users"
urlpatterns = [
    path("~redirect/", view=user_redirect_view, name="redirect"),
    path("~update/", view=user_update_view, name="update"),
    path("<str:username>/", view=user_detail_view, name="detail"),
    path("api/youtube-links/", view=fetch_youtube_links, name="fetch_youtube_links"),
    # path('api/get-teacher-students/', view=get_teacher_students, name='get_teacher_students'),
]

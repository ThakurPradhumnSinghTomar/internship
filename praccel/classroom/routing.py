from django.urls import re_path

from praccel.classroom.teacher_consumer import TeacherPracticeAudioConsumer


from . import consumers

websocket_urlpatterns = [
    re_path(r"ws/classroom-audio/$", consumers.ClassroomAudioConsumer.as_asgi()),
    re_path(r"ws/teacher-reading/$", TeacherPracticeAudioConsumer.as_asgi(),),
]

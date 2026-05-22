from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("contact-us/", views.ContactUsView.as_view(), name="contact"),
]

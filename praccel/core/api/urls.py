from django.urls import path

from praccel.core import views
from praccel.core.api.views import ActiveAnnouncementsView, ExpertListView, RegisterationDropdownView, app_version_check

urlpatterns = [
    path("banners/", views.BannerListView.as_view(), name="banners"),
    path("carousels/", views.CarouselListView.as_view(), name="carousel"),
    path("site-config/", views.SiteConfigView.as_view(), name="site-config"),
    path("check-app-version/", app_version_check),
    path("announcements/active/", ActiveAnnouncementsView.as_view(), name="active-announcements"),
    path("registeration-dropdown/", RegisterationDropdownView.as_view(), name="reg-dropdown"),
    path("experts/", ExpertListView.as_view()),
]

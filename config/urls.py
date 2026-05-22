# config/urls.py
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path
from django.views import defaults as default_views
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.authtoken.views import obtain_auth_token

from config.schema_v2 import V2SchemaGenerator
from praccel.users.custom_token_view import (
    CustomTokenObtainPairView,
    CustomTokenRefreshView,
    LogoutView,
)
from praccel.users.views import fetch_youtube_links, get_teacher_students

# Define the custom settings for your V2 documentation
v2_settings = {
    "TITLE": "Praccel API v2",
    "DESCRIPTION": "This documentation covers **v2 endpoints only**.\n\n"
    "Note: Older APIs (v1) remain available at `/api/docs/`.",
    "VERSION": "2.0.0",
    "SERVERS": [
        {"url": "http://12_7.0.0.1:8000", "description": "Local Server"},
        {"url": "https://praccel.com", "description": "Production Server"},
    ],
}

urlpatterns = [
    # Django Admin, use {% url 'admin:index' %}
    path(settings.ADMIN_URL, admin.site.urls),
    # User management
    path("users/", include("praccel.users.urls", namespace="users")),
    path("accounts/", include("allauth.urls")),
    path(
        "accounts-rest/login/",
        CustomTokenObtainPairView.as_view(),
        name="token_obtain_pair",
    ),
    # path("accounts-rest/", include("dj_rest_auth.urls")),
    path("ckeditor/", include("ckeditor_uploader.urls")),
    # Your stuff: custom urls includes go here
    path("core/", include("praccel.core.urls"), name="core"),
    path("api/youtube-links/", fetch_youtube_links, name="fetch_youtube_links"),
    path(
        "api/get-teacher-students/", get_teacher_students, name="get_teacher_students"
    ),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
if settings.DEBUG:
    # Static file serving when using Gunicorn + Uvicorn for local web socket development
    urlpatterns += staticfiles_urlpatterns()

# API URLS
urlpatterns += [
    # API base url
    path("api/", include("config.api_router")),
    # DRF auth token
    path("auth-token/", obtain_auth_token),
    path("api/login/refresh/", CustomTokenRefreshView.as_view(), name="token_refresh"),
    path("api/logout/", LogoutView.as_view(), name="api_logout"),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="api-schema"),
        name="api-docs",
    ),
    # VERSION 2 APIS ..
    path("api/v2/", include("config.api_router_v2")),
    path(
        "api/v2/schema/",
        SpectacularAPIView.as_view(
            generator_class=V2SchemaGenerator, custom_settings=v2_settings
        ),
        name="api-schema-v2",
    ),
    path(
        "api/v2/docs/",
        SpectacularSwaggerView.as_view(url_name="api-schema-v2"),
        name="api-docs-v2",
    ),
    # For flat pages like privacy policy and terms and conditions
    path("", TemplateView.as_view(template_name="pages/home.html"), name="home"),
    path("", include("django.contrib.flatpages.urls")),
]

if settings.DEBUG:
    # This allows the error pages to be debugged during development, just visit
    # these url in browser to see how these error pages look like.
    urlpatterns += [
        path(
            "400/",
            default_views.bad_request,
            kwargs={"exception": Exception("Bad Request!")},
        ),
        path(
            "403/",
            default_views.permission_denied,
            kwargs={"exception": Exception("Permission Denied")},
        ),
        path(
            "404/",
            default_views.page_not_found,
            kwargs={"exception": Exception("Page not Found")},
        ),
        path("500/", default_views.server_error),
    ]
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar

        urlpatterns = [path("__debug__/", include(debug_toolbar.urls))] + urlpatterns

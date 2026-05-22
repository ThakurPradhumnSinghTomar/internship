from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SchoolConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "praccel.school"
    verbose_name = _("Schools")

from ckeditor.widgets import CKEditorWidget
from django import forms
from django.contrib import admin
from django.contrib.admin import ModelAdmin
from django.contrib.flatpages.admin import FlatPageAdmin
from django.contrib.flatpages.forms import FlatpageForm
from django.contrib.flatpages.models import FlatPage
from django.forms import JSONField as JSONFormField

from praccel.core.models import (
    FAQ,
    Announcement,
    AnnouncementImage,
    Banner,
    Carousel,
    City,
    Continent,
    Country,
    RegisterationDropdown,
    State,
    Topic,
    UpdateImage,
)


# Register your models here.
@admin.register(Continent)
class ContinentAdmin(ModelAdmin):
    list_display = ["name"]


@admin.register(Country)
class CountryAdmin(ModelAdmin):
    list_display = ["continent", "name", "iso2", "iso3"]
    list_filter = ("continent",)


@admin.register(State)
class StateAdmin(ModelAdmin):
    list_display = ["country", "name", "iso2"]
    list_filter = ("country",)


@admin.register(City)
class CityAdmin(ModelAdmin):
    list_display = ["state", "name"]
    list_filter = ("state",)


admin.site.unregister(FlatPage)


class FlatpageAdminForm(FlatpageForm):
    content = forms.CharField(label="Content", widget=CKEditorWidget())


@admin.register(FlatPage)
class FlatPageAdmin(FlatPageAdmin):
    form = FlatpageAdminForm


@admin.register(Topic)
class TopicAdmin(ModelAdmin):
    list_display = ["name"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(FAQ)
class FAQAdmin(ModelAdmin):
    list_display = ["question", "answer"]
    list_filter = ("topic",)
    prepopulated_fields = {"slug": ("question",)}


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "type", "order")
    list_filter = ("type",)


@admin.register(Carousel)
class CarouselAdmin(admin.ModelAdmin):
    list_display = ("title", "type")
    list_filter = ("type",)
    search_fields = ("title",)


@admin.register(UpdateImage)
class UpdateImageAdmin(admin.ModelAdmin):
    list_display = ("id", "active", "created_at")
    list_filter = ("active",)


class AnnouncementImageInline(admin.TabularInline):
    model = AnnouncementImage
    extra = 1
    fields = ("image", "order")
    ordering = ("order",)


class AnnouncementForm(forms.ModelForm):
    details_text = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "rows": 10,
                "style": "width: 95%; height: 250px; font-family: monospace;"
            }
        ),
        required=False,
        help_text="Enter one detail per line. Blank lines will be ignored."
    )

    # Fix: treat JSON fields as real JSON, not plain text
    details_link_positions = JSONFormField(required=False)

    class Meta:
        model = Announcement
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Populate details_text from list
        if self.instance and isinstance(self.instance.details, list):
            self.fields["details_text"].initial = "\n".join(self.instance.details)

        # Improve admin UI for JSON fields
        self.fields["details_link_positions"].widget = forms.Textarea(attrs={"rows": 3})
        self.fields["details_link_positions"].help_text = "Format example: {\"37\": [{\"pos\": 6, \"url\": \"https://link1.com\"}]}"

    def clean(self):
        cleaned = super().clean()
        text = cleaned.get("details_text", "")
        cleaned["details"] = [
            line.strip() for line in text.split("\n") if line.strip()
        ]
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)

        instance.details = self.cleaned_data.get("details", [])

        # Prevent NULL
        instance.details_link_positions = (
            self.cleaned_data.get("details_link_positions") or {}
        )

        if commit:
            instance.save()
        return instance


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    form = AnnouncementForm

    list_display = ("title", "banner", "created_at", "is_active")
    list_filter = ("banner", "is_active")
    search_fields = ("title", "subtitle", "summary")

    inlines = [AnnouncementImageInline]

    fieldsets = (
        ("Basic Information", {
            "fields": ("banner", "title", "subtitle", "summary", "is_active")
        }),
        ("Detail Content", {
            "fields": (
                "details_text",
            ),
            "description": "This section controls the main body text in the slide-out details UI."
        }),
        ("Detail Formatting", {
            "fields": (
                "details_bold_line_indices",
                "details_link_positions",
            ),
            "description": "Use these to add bold lines and inline links inside detail lines."
        }),
        ("Links & Button", {
            "fields": (
                "button_text",
                "button_url",
            ),
            "description": "Configure bottom button and any standalone links."
        }),
    )

    def duplicate_announcement(modeladmin, request, queryset):
        for obj in queryset:
            img_set = list(obj.images.all())

            obj.pk = None          # Duplicate main Announcement
            obj.title = obj.title + " (Copy)"
            obj.save()

            # Duplicate images
            for img in img_set:
                img.pk = None
                img.announcement = obj
                img.save()

    def toggle_announcement_status(modeladmin, request, queryset):
        for obj in queryset:
            queryset.filter(pk=obj.pk).update(is_active=not obj.is_active)

    toggle_announcement_status.short_description = "Toggle announcement active status"
    duplicate_announcement.short_description = "Duplicate selected announcements"
    actions = [duplicate_announcement, toggle_announcement_status]


@admin.register(RegisterationDropdown)
class RegisterationDropdownAdmin(admin.ModelAdmin):
    list_display = ("label", "order", "url")

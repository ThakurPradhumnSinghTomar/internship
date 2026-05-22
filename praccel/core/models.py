from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from django_extensions.db.models import TimeStampedModel


# Create your models here.
class Continent(models.Model):
    name = models.CharField(verbose_name=_("Continent Name"), max_length=100)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Continent")
        verbose_name_plural = _("Continents")


class Country(models.Model):
    continent = models.ForeignKey(
        Continent,
        related_name="countries",
        verbose_name=_("Continent"),
        on_delete=models.CASCADE,
    )
    name = models.CharField(verbose_name=_("Country Name"), max_length=100)
    iso2 = models.CharField(
        verbose_name=_("Country ISO2 Code"), max_length=2, null=True
    )
    iso3 = models.CharField(
        verbose_name=_("Country ISO3 Code"), max_length=3, null=True
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Country")
        verbose_name_plural = _("Countries")


class State(models.Model):
    country = models.ForeignKey(
        Country,
        verbose_name=_("Country"),
        related_name="states",
        on_delete=models.CASCADE,
    )
    name = models.CharField(verbose_name=_("State Name"), max_length=100)
    iso2 = models.CharField(verbose_name=_("State ISO2 Code"), max_length=2, null=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("State")
        verbose_name_plural = _("States")


class City(models.Model):
    state = models.ForeignKey(
        State, verbose_name=_("State"), related_name="cities", on_delete=models.CASCADE
    )
    name = models.CharField(verbose_name=_("City Name"), max_length=100)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("City")
        verbose_name_plural = _("Cities")


class Topic(models.Model):
    name = models.CharField(_("name"), max_length=150)
    slug = models.SlugField(_("slug"), max_length=150)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = _("Topic")
        verbose_name_plural = _("Topics")


class FAQ(TimeStampedModel):
    question = models.TextField(_("Question"))
    slug = models.SlugField(_("Slug"), max_length=100)
    answer = models.TextField(_("Answer"), blank=True)
    topic = models.ForeignKey(
        Topic, on_delete=models.DO_NOTHING, verbose_name=_("Topic"), related_name="faqs"
    )
    is_visible_for_student = models.BooleanField(
        verbose_name=_("Visible to Student?"), default=False
    )
    is_visible_for_teacher = models.BooleanField(
        verbose_name=_("Visible to Teacher?"), default=False
    )
    order = models.IntegerField(verbose_name=_("Sequence Number:"), default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("Created By"),
        blank=True,
        null=True,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("Updated By"),
        blank=True,
        null=True,
    )

    @property
    def topic_name(self):
        return self.topic.name

    def __str__(self):
        return self.question

    class Meta:
        verbose_name = _("Frequent Asked Question")
        verbose_name_plural = _("Frequently Asked Questions")
        ordering = ("order",)


class Banner(models.Model):
    TYPE_CHOICES = (
        ("web", "Website"),
        ("app", "App"),
    )

    image = models.FileField(upload_to="frontend/banners/", blank=True, null=True)
    image_responsive = models.FileField(upload_to="frontend/banners/", blank=True, null=True)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    order = models.PositiveIntegerField(default=0)
    title = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.type.capitalize()} Banner ({self.title})"


class Announcement(models.Model):
    banner = models.ForeignKey(
        Banner,
        on_delete=models.CASCADE,
        related_name="announcements"
    )

    title = models.CharField(max_length=255)
    subtitle = models.CharField(max_length=255, blank=True)

    # Small text shown under the card
    summary = models.CharField(max_length=300, blank=True)

    # Line-by-line details inside the slideout panel
    details = models.JSONField(
        default=list,
        blank=True,
        help_text="Enter a list of details. Example: [\"Point one\", \"Point two\", \"Point three\"]"
    )

    details_bold_line_indices = models.CharField(
        max_length=255,
        blank=True,
        help_text="Enter the line numbers (0-based) that should appear bold. Example: 0,2"
    )

    details_link_positions = models.JSONField(
        default=dict,
        blank=True,
        help_text="Links per detail line. Example: {\"0\": [{\"pos\": 2, \"url\": \"http://...\"}]}"
    )

    button_url = models.URLField(
        blank=True,
        null=True,
        help_text="Optional button url for the announcement."
    )

    button_text = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Text to display on the action button. Example: 'Register Now', 'Know More'"
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class AnnouncementImage(models.Model):
    announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name="images"
    )

    image = models.FileField(upload_to="frontend/announcement_images/")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]   # Automatically sorts images

    def __str__(self):
        return f"Image for {self.announcement.title} ({self.order})"


class Carousel(models.Model):
    TYPE_CHOICES = (
        ("web", "Website"),
        ("app", "App"),
    )

    image = models.FileField(upload_to="frontend/carousels/", blank=True, null=True)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    title = models.CharField(max_length=250, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    links = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.title or 'Carousel'} ({self.type})"


class UpdateImage(models.Model):
    image = models.ImageField(upload_to="update_images/")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "App Update Dialog Box Image"
        verbose_name_plural = "App Update Dialog Box Images"

    def __str__(self):
        return f"Image {self.pk} (Active: {self.active})"


class RegisterationDropdown(models.Model):
    label = models.CharField(max_length=250)
    url = models.URLField(
        blank=True,
        null=True,
        help_text="Optional: Link to the Google Registration Form or any external form."
    )

    order = models.PositiveIntegerField(
        default=0,
        help_text="Lower numbers appear first in the dropdown."
    )

    class Meta:
        verbose_name = "Registration Dropdown"
        verbose_name_plural = "Registration Dropdowns"

    def __str__(self):
        return self.label

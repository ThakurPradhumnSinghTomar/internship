from praccel.assignment.models import Expert
from praccel.core.models import Banner, Announcement, AnnouncementImage, RegisterationDropdown
from rest_framework import serializers
from rest_framework.serializers import ModelSerializer
import os

from django.core.files.storage import default_storage


from praccel.core.models import FAQ


class ContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=30)
    email = serializers.EmailField(required=False)
    mobile = serializers.CharField(required=False, max_length=30)
    content = serializers.CharField(required=True)


class FAQSerializer(ModelSerializer):
    class Meta:
        model = FAQ
        fields = ["topic_name", "question", "answer"]


class AnnouncementImageSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    image_download_url = serializers.SerializerMethodField()

    class Meta:
        model = AnnouncementImage
        fields = [
            "order",
            "image",
            "image_download_url",
        ]

    def get_image(self, obj):
        """
        Preview / inline image URL
        """
        request = self.context.get("request")
        if not obj.image:
            return None

        url = obj.image.url
        return request.build_absolute_uri(url) if request else url

    def get_image_download_url(self, obj):
        """
        Forces file download using presigned S3 URL
        """
        if not obj.image:
            return None

        storage = default_storage

        # IMPORTANT: real S3 key = location + name
        key = f"{storage.location}/{obj.image.name}"
        filename = os.path.basename(obj.image.name)

        return storage.connection.meta.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": storage.bucket_name,
                "Key": key,
                "ResponseContentDisposition": (
                    f'attachment; filename="{filename}"'
                ),
            },
            ExpiresIn=3600,  # 1 hour
        )


class AnnouncementSerializer(serializers.ModelSerializer):
    images = AnnouncementImageSerializer(many=True, read_only=True)

    class Meta:
        model = Announcement
        fields = [
            "id",
            "title",
            "subtitle",
            "summary",

            # formatted detail fields
            "details",
            "details_bold_line_indices",
            "details_link_positions",

            # button + registration
            "button_text",
            "button_url",

            # images
            "images",

            # active flag (only if needed)
            # "is_active",
        ]


class BannerSerializer(serializers.ModelSerializer):
    announcement = serializers.SerializerMethodField()
    banner_image = serializers.SerializerMethodField()
    banner_download_url = serializers.SerializerMethodField()

    class Meta:
        model = Banner
        fields = [
            "id",
            "type",
            "banner_image",
            "banner_download_url",
            "image_responsive",
            "announcement",
        ]

    def get_banner_download_url(self, obj):
        if not obj.image:
            return None

        storage = default_storage

        # REAL S3 KEY = location + name
        key = f"{storage.location}/{obj.image.name}"
        filename = os.path.basename(obj.image.name)

        return storage.connection.meta.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": storage.bucket_name,
                "Key": key,  # ✅ media/frontend/banners/...
                "ResponseContentDisposition": (
                    f'attachment; filename="{filename}"'
                ),
            },
            ExpiresIn=3600,
        )

    def get_banner_image(self, obj):
        """
        Inline/preview image URL (normal behavior)
        """
        request = self.context.get("request")
        if not obj.image:
            return None

        url = obj.image.url
        return request.build_absolute_uri(url) if request else url

    def get_announcement(self, obj):
        """
        Uses prefetched announcements (safe & efficient)
        """
        announcement = next(iter(obj.announcements.all()), None)
        if not announcement:
            return None

        return AnnouncementSerializer(
            announcement,
            context=self.context
        ).data


class RegistrationDropDownSerailizer(serializers.ModelSerializer):
    class Meta:
        model = RegisterationDropdown
        fields = ["id", "label", "url"]


class ExpertSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expert
        fields = ["id", "expert_name", "expert_details"]

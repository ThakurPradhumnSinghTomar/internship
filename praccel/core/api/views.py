from django.db.models import Prefetch
import random
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from praccel.assignment.models import Expert
from praccel.core.api.serializers import AnnouncementSerializer, ContactSerializer, ExpertSerializer, FAQSerializer, BannerSerializer, RegistrationDropDownSerailizer
from praccel.core.email_service import EmailService
from praccel.core.models import FAQ, Announcement, Banner, RegisterationDropdown, UpdateImage
from rest_framework.decorators import api_view, permission_classes
from packaging import version
from constance import config


@extend_schema(tags=["Core"])
class ContactUsView(APIView):
    permission_classes = []
    authentication_classes = []

    def post(self, request):
        serializer = ContactSerializer(data=request.data)
        if serializer.is_valid(raise_exception=True):
            if serializer.data.get("email") or serializer.data.get("mobile"):
                EmailService.send_contact_notification(
                    name=serializer.data["name"],
                    email=serializer.data.get("email"),
                    mobile=serializer.data.get("mobile"),
                    content=serializer.data["content"],
                )

                if serializer.data.get("email"):
                    EmailService.send_contact_confirmation(
                        user_email=serializer.data["email"]
                    )

                return Response(
                    data={"detail": "Submission Successful."},
                    status=status.HTTP_200_OK,
                )
            return Response(
                {"detail": "Email or mobile is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )


@extend_schema(tags=["Core"])
class FAQViewSet(ModelViewSet):
    queryset = FAQ.objects.all()
    serializer_class = FAQSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_queryset(self):
        queryset = super().get_queryset()
        # filters = (
        #     Q(is_visible_for_student=self.request.user.is_student)
        #     if self.request.user.is_student
        #     else Q(is_visible_for_teacher=self.request.user.is_teacher)
        # )
        # queryset = queryset.filter(filters)

        topic = self.request.query_params.get("topic")

        queryset = queryset.filter(
            Q(topic__slug__iexact=topic) | Q(topic__name__iexact=topic)
        )

        return queryset


@api_view(["GET"])
@permission_classes([AllowAny])
def app_version_check(request):

    current_version = request.GET.get("current_version")
    if not current_version:
        return Response({"error": "current_version parameter is required"}, status=400)

    latest = config.ANDROID_LATEST_VERSION
    minimum = config.ANDROID_MIN_SUPPORTED_VERSION

    curr = version.parse(current_version)
    images = UpdateImage.objects.filter(active=True)
    image_url = random.choice(list(images)).image.url if images.exists() else None

    if curr < version.parse(minimum):
        return Response({
            "update_required": True,
            "mandatory": True,
            "latest_version": latest,
            "message": "Please update the app to continue.",
            "image_url": image_url
        })

    if curr < version.parse(latest):
        return Response({
            "update_required": True,
            "mandatory": False,
            "latest_version": latest,
            "message": "A new update is available.",
            "image_url": image_url
        })

    return Response({
        "update_required": False,
        "mandatory": False,
        "message": "You are up to date."
    })


class ActiveAnnouncementsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        banner_type = request.query_params.get("type")  # ?type=app or ?type=web etc.

        banner_qs = Banner.objects.all().order_by("order")

        # filter by type if provided
        if banner_type:
            banner_qs = banner_qs.filter(type=banner_type)

        # IMPORTANT: apply order before prefetch
        banner_qs = (
            banner_qs
            .prefetch_related(
                Prefetch(
                    "announcements",
                    queryset=Announcement.objects.filter(is_active=True)
                    .prefetch_related("images"),
                )
            )
        )

        data = [
            BannerSerializer(banner, context={"request": request}).data
            for banner in banner_qs
            if banner.announcements.exists()
        ]

        return Response(
            {"status": "success", "data": data},
            status=status.HTTP_200_OK
        )


class RegisterationDropdownView(ListAPIView):
    """
    View to List all the Registeration Dropdown for Webapp
    """
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = RegistrationDropDownSerailizer
    queryset = RegisterationDropdown.objects.all().order_by("order")


class ExpertListView(ListAPIView):
    queryset = Expert.objects.all()
    serializer_class = ExpertSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    pagination_class = None


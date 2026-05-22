from constance import config
from constance import settings as constance_settings
from django.conf import settings
from django.contrib.messages.views import SuccessMessageMixin
from django.core.mail import send_mail
from django.urls import reverse_lazy
from django.views.generic import FormView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.core.forms import ContactForm
from praccel.core.models import Banner, Carousel
from praccel.core.serializers import BannerSerializer, CarouselSerializer


class ContactUsView(SuccessMessageMixin, FormView):
    template_name = "core/contact.html"
    form_class = ContactForm
    success_url = reverse_lazy("core:contact")
    success_message = "Form Submitted Successfully."

    def post(self, request, *args, **kwargs):
        form = self.get_form()
        if form.is_valid():
            if form.cleaned_data["email"] or form.cleaned_data["mobile"]:
                return self.form_valid(form)
            form.add_error("email", "Email or mobile is required.")
            form.add_error("mobile", "Email or mobile is required.")
            return self.form_invalid(form)
        else:
            return self.form_invalid(form)

    def form_valid(self, form):
        send_mail(
            "Contact Us",
            f"Contact Details: \n"
            f"Name: {form.cleaned_data['name']}, \n"
            f"Email: {form.cleaned_data['email']}, \n"
            f"Mobile: {form.cleaned_data['mobile']}, \n"
            f"Content: {form.cleaned_data['content']}\n",
            from_email=settings.DEFAULT_FROM_EMAIL,
            auth_password=settings.EMAIL_HOST_PASSWORD,
            recipient_list=[settings.DEFAULT_TO_EMAIL],
        )
        return super().form_valid(form)


class SiteConfigView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            config_data = {
                key: getattr(config, key) for key in constance_settings.CONFIG.keys()
            }

            # Explicitly flatten to avoid double wrapping
            return Response(
                {
                    "message": "Site configuration fetched successfully.",
                    "errors": [],
                    "data": config_data,
                    "status": "success",
                },
                status=200,
            )

        except Exception as e:
            return Response(
                {
                    "message": "Failed to fetch site configuration.",
                    "errors": [str(e)],
                    "data": {},
                    "status": "failure",
                },
                status=500,
            )


class BannerListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not config.SHOW_BANNERS:
            return Response([])  # banners disabled globally

        banner_type = request.GET.get("type", "web")
        banners = Banner.objects.filter(type=banner_type).order_by("order")
        serializer = BannerSerializer(banners, many=True)
        return Response(serializer.data)


class CarouselListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not config.SHOW_CAROUSELS:
            return Response([])  # carousels disabled globally

        carousel_type = request.GET.get("type", "web")
        carousels = Carousel.objects.filter(type=carousel_type)
        serializer = CarouselSerializer(carousels, many=True)
        return Response(serializer.data)

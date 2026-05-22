from rest_framework import serializers

from .models import Banner, Carousel


class BannerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Banner
        fields = ["id", "order", "image", "image_responsive", "type"]


class CarouselSerializer(serializers.ModelSerializer):
    class Meta:
        model = Carousel
        fields = ["id", "image", "title", "description", "links", "type"]

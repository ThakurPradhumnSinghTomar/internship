from rest_framework import serializers

from praccel.school.models import Standard, Textbook, TextbookChapter
from praccel.assignment.models import PartsOfSpeechDetail


class TextbookChapterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TextbookChapter
        fields = ["id", "title", "type", "sequence_number"]


class StandardSimpleSerializer(serializers.ModelSerializer):
    # name = serializers.SerializerMethodField()

    class Meta:
        model = Standard
        fields = ("name", "academic_year")

    # def get_name(self, obj):
    #     return str(obj.name)  # converts integer to string


class TextbookSerializer(serializers.ModelSerializer):
    standard = StandardSimpleSerializer(read_only=True)
    chapters = TextbookChapterSerializer(many=True, read_only=True)

    class Meta:
        model = Textbook
        fields = ["id", "name", "standard", "chapters"]
        depth = 1


class PartsOfSpeechDetailSerializer(serializers.ModelSerializer):

    type_display = serializers.CharField(
        source="get_part_of_speech_type_display", read_only=True
    )
    media = serializers.SerializerMethodField()

    class Meta:
        model = PartsOfSpeechDetail
        fields = [
            "id",
            "part_of_speech_type",
            "type_display",
            "definition",
            "usage",
            "examples",
            "easy_trick",
            "media",
        ]

    def get_media(self, obj):
        """Return absolute media URL if available, otherwise None."""
        if obj.media:
            request = self.context.get("request")
            if request:
                return request.build_absolute_uri(obj.media.url)
            return obj.media.url
        return None

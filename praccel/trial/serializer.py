from praccel.assignment.models import Expert, ReadingContentWordsMapping, WordContentAudios
from praccel.assignment.api.serializers import ReadingContentWordsMappingSerializer
from rest_framework import serializers


class WordContentBulkUploadSerializer(serializers.Serializer):
    excel_file = serializers.FileField()
    audio_files = serializers.FileField()

    def validate_excel_file(self, value):
        if not value.name.endswith((".xlsx", ".xls")):
            raise serializers.ValidationError(
                "Only Excel files (.xlsx, .xls) are allowed"
            )
        return value

    def validate_audio_files(self, value):
        if not value.name.endswith(".zip"):
            raise serializers.ValidationError("Audio files must be in a ZIP archive")
        return value


class TrailSerializer(serializers.ModelSerializer):
    # misspelled_words = serializers.SerializerMethodField()

    def get_misspelled_words(self, obj):
        # print("\nDEBUG SubmittedRecordingsSerializer.get_misspelled_words:")
        # print(f"Context received: {self.context}")
        # print(f"Student from context: {self.context.get('student')}")

        return ReadingContentWordsMappingSerializer(
            obj.misspelled_words.all(), many=True, context=self.context
        ).data

    class Meta:
        model = ReadingContentWordsMapping
        fields = ["reading_content", "word_content", "index"]
        # read_only_fields = ["id", "content"]


class ExpertSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expert
        fields = ["id", "expert_name", "expert_details"]


class WordContentAudioSerializer(serializers.ModelSerializer):
    word = serializers.CharField(source="word_content.word", read_only=True)
    part_of_speech = serializers.CharField(source="word_content.part_of_speech", read_only=True)
    expert_name = serializers.CharField(source="expert.expert_name", read_only=True)

    loudness_display = serializers.SerializerMethodField()
    loudness_label = serializers.SerializerMethodField()

    class Meta:
        model = WordContentAudios
        fields = [
            "id",
            "word",
            "part_of_speech",
            "expert_name",
            "expert_audio",
            "default",
            "loudness_display",
            "loudness_label",
        ]

    def get_loudness_display(self, obj):
        if obj.loudness is None:
            return None
        return f"{round(obj.loudness, 2)} LUFS"

    def get_loudness_label(self, obj):
        loud = obj.loudness
        if loud is None:
            return "Not Measured"

        if loud >= -15:
            return "Loud"
        elif -18 <= loud < -15:
            return "Normal"
        elif -24 <= loud < -18:
            return "Quiet"
        else:
            return "Very Quiet"


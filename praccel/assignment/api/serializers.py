# praccel/assignment/api/serializers.py
from rest_framework import serializers

from praccel.assignment.models import (
    Assignment,
    QuizQuestion,
    QuizQuestionOption,
    ReadingContent,
    ReadingContentAudios,
    ReadingContentImages,
    ReadingContentMeaningMapping,
    ReadingContentWordsMapping,
    StudentReadingContentMap,
    SubmittedRecordings,
    WordContent,
    WordContentAudios,
)
from praccel.users.api.serializers import StudentSerializer


class ReadingContentAudioSerializer(serializers.ModelSerializer):
    expert_name = serializers.CharField(source="expert.expert_name")

    class Meta:
        model = ReadingContentAudios
        fields = ["expert_audio", "expert_name"]


class WordContentAudioSerializer(serializers.ModelSerializer):
    expert_name = serializers.CharField(source="expert.expert_name")

    class Meta:
        model = WordContentAudios
        fields = ["expert_audio", "expert_name"]


class ReadingContentImagesSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReadingContentImages
        fields = [
            "word_index",
            "high_resolution",
            "medium_resolution",
            "low_resolution",
        ]


class WordContentSerializer(serializers.ModelSerializer):
    expert_audio = serializers.SerializerMethodField()
    expert_name = serializers.SerializerMethodField()
    index = serializers.SerializerMethodField()

    def get_index(self, obj):
        """Return the index of this word within the reading content, if available."""
        # The reading_content instance is passed via serializer context
        reading_content = self.context.get("reading_content")
        if not reading_content:
            return None

        mapping = (
            ReadingContentWordsMapping.objects.filter(
                reading_content=reading_content,
                word_content=obj
            )
            .values_list("index", flat=True)
            .first()
        )
        return mapping

    def _get_section_expert(self, request):
        # print("DEBUG WordContentSerializer._get_section_expert:")
        # print(f"Request: {request}")
        if hasattr(request.user, "student"):
            # print(f"User has student: {request.user.student}")
            return (
                request.user.student.section.expert
                if request.user.student.section
                else None
            )
        elif hasattr(request.user, "teacher"):
            section = self.context.get("section")
            # print(f"User is teacher, section from context: {section}")
            return section.expert if section else None
        return None

    def get_expert_audio(self, obj):
        default_audio = obj.expert_audios.filter(default=True).first()
        if default_audio:
            return WordContentAudioSerializer(default_audio).data["expert_audio"]
        return None

    def get_expert_name(self, obj):
        default_audio = obj.expert_audios.filter(default=True).first()
        if default_audio:
            return default_audio.expert.expert_name
        return None

    # def get_expert_audio(self, obj):
    #     # print("\nDEBUG WordContentSerializer.get_expert_audio:")
    #     # print(f"Context: {self.context}")
    #     request = self.context.get('request')
    #     section = self.context.get('section')
    #     # print(f"Request: {request}")
    #     # print(f"Section: {section}")

    #     if not request and not section:
    #         #print("No request or section in context")
    #         return None

    #     section_expert = None
    #     if section:
    #         section_expert = section.expert
    #         #print(f"Got expert from section: {section_expert}")

    #     if section_expert:
    #         word_audio = obj.expert_audios.filter(default=True).first()
    #         if word_audio:
    #             print(f"Found audio for section expert: {word_audio}")
    #             return WordContentAudioSerializer(word_audio).data['expert_audio']

    #     # Fallback to default audio
    #     default_audio = obj.expert_audios.filter(default=True).first()
    #     if default_audio:
    #         print(f"Found default audio: {default_audio}")
    #         return WordContentAudioSerializer(default_audio).data['expert_audio']

    #     #print("No audio found")
    #     return None

    # def get_expert_name(self, obj):
    #     # print("\nDEBUG WordContentSerializer.get_expert_name:")
    #     # print(f"Context: {self.context}")
    #     request = self.context.get('request')
    #     section = self.context.get('section')
    #     # print(f"Request: {request}")
    #     # print(f"Section: {section}")

    #     if not request and not section:
    #         # print("No request or section in context")
    #         return None

    #     section_expert = None
    #     if section:
    #         section_expert = section.expert
    #         # print(f"Got expert from section: {section_expert}")

    #     if section_expert:
    #         word_audio = obj.expert_audios.filter(expert=section_expert).first()
    #         if word_audio:
    #             # print(f"Found audio for section expert: {word_audio}")
    #             return word_audio.expert.expert_name

    #     # Fallback to default audio's expert
    #     default_audio = obj.expert_audios.filter(default=True).first()
    #     if default_audio:
    #         # print(f"Found default audio: {default_audio}")
    #         return default_audio.expert.expert_name

    #     # print("No expert name found")
    #     return None

    class Meta:
        model = WordContent
        fields = ["word", "part_of_speech", "expert_audio", "expert_name", "index"]


class FilteredListSerializer(serializers.ListSerializer):
    def to_representation(self, data):
        if hasattr(self.context["request"].user, "student"):
            data = data.filter(
                reading_content_for_assignments_or_students__student__user=self.context[
                    "request"
                ].user
            )
        return super().to_representation(data)


class ReadingContentMeaningMappingSerializer(serializers.ModelSerializer):
    word_phrase = serializers.CharField(source="meaning.word_phrase")
    type = serializers.CharField(source="meaning.type")
    generic_meaning = serializers.CharField(
        source="meaning.generic_meaning", allow_null=True
    )
    root_word = serializers.CharField(source="meaning.root_word", allow_null=True)
    media = serializers.SerializerMethodField()
    example = serializers.CharField(source="meaning.example", allow_null=True)

    class Meta:
        model = ReadingContentMeaningMapping
        fields = [
            "word_phrase",
            "type",
            "generic_meaning",
            "root_word",
            "media",
            "example",
            "passage_meaning",
            "passage_meaning_kannada",
            "passage_meaning_marathi",
            "passage_meaning_urdu",
            "passage_meaning_hindi",
            "index",
        ]

    def get_media(self, obj):
        return obj.meaning.media.url if obj.meaning.media else None

    def to_representation(self, instance):
        """
        Override to filter meaning translations based on user preferences
        """
        data = super().to_representation(instance)
        request = self.context.get('request')
        
        # Only filter if request is available
        if request and hasattr(request, 'user') and request.user.is_authenticated:
            try:
                from praccel.users.models import UserPreferences
                prefs = UserPreferences.objects.get(user=request.user)
                
                # Remove fields based on user preferences
                if not prefs.show_kannada_meanings:
                    data.pop('passage_meaning_kannada', None)
                
                if not prefs.show_marathi_meanings:
                    data.pop('passage_meaning_marathi', None)
                
                if not prefs.show_urdu_meanings:
                    data.pop('passage_meaning_urdu', None)
                
                if not prefs.show_hindi_meanings:
                    data.pop('passage_meaning_hindi', None)
            except Exception:
                # If there's any error, return unfiltered data (preserve existing behavior)
                pass
        
        return data


class ReadingContentSerializer(serializers.ModelSerializer):
    words = serializers.SerializerMethodField()
    expert_audio = serializers.SerializerMethodField()
    expert_name = serializers.SerializerMethodField()
    content_images = ReadingContentImagesSerializer(many=True, read_only=True)
    meanings = ReadingContentMeaningMappingSerializer(
        source='meaning_mappings', many=True, read_only=True
    )
    timed_transcript = serializers.SerializerMethodField()
    coloring_image_url = serializers.SerializerMethodField()
    submitted_coloring_image_url = serializers.SerializerMethodField()
    quiz_status = serializers.SerializerMethodField()
    coloring_status = serializers.SerializerMethodField()

    def get_timed_transcript(self, obj):
        """Return parsed Azure transcript for the selected expert or default audio."""
        request = self.context.get("request")
        section_expert = self._get_section_expert(request) if request else None

        # Find audio for this expert or fallback to default
        audio_qs = obj.expert_audios.all()
        audio = None
        if section_expert:
            audio = audio_qs.filter(expert=section_expert).first()
        if not audio:
            audio = audio_qs.filter(default=True).first()

        if not audio or not audio.timed_transcript:
            return None

        from praccel.utils.azure_parser import parse_azure_response
        return parse_azure_response(audio.timed_transcript)

    def get_words(self, obj):
        """Attach index info to each word using the mapping model (preserves order and duplicates)."""
        # Prefetch expert audios efficiently
        mappings = (
            ReadingContentWordsMapping.objects
            .filter(reading_content=obj)
            .select_related("word_content")
            .order_by("index")
        )

        request = self.context.get("request")
        section_expert = self._get_section_expert(request) if request else None

        words_data = []
        for mapping in mappings:
            word_obj = mapping.word_content
            word_audio_qs = word_obj.expert_audios.all()

            # Prefer section expert, fallback to default
            word_audio = None
            if section_expert:
                word_audio = word_audio_qs.filter(expert=section_expert).first()
            if not word_audio:
                word_audio = word_audio_qs.filter(default=True).first()

            word_audio_url = (
                word_audio.expert_audio.url if word_audio and word_audio.expert_audio else None
            )
            expert_name = (
                word_audio.expert.expert_name if word_audio and word_audio.expert else None
            )

            words_data.append({
                "word": word_obj.word,
                "part_of_speech": word_obj.part_of_speech,
                "expert_audio": word_audio_url,
                "expert_name": expert_name,
                "index": mapping.index,
            })

        return words_data

    def _get_section_expert(self, request):
        if hasattr(request.user, 'student'):
            return request.user.student.section.expert if request.user.student.section else None
        elif hasattr(request.user, 'teacher'):
            section = self.context.get('section')
            return section.expert if section else None
        return None

    def get_expert_audio(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        section_expert = self._get_section_expert(request)
        if section_expert:
            reading_audio = obj.expert_audios.filter(expert=section_expert).first()
            if reading_audio:
                return ReadingContentAudioSerializer(reading_audio).data['expert_audio']
        default_audio = obj.expert_audios.filter(default=True).first()
        if default_audio:
            return ReadingContentAudioSerializer(default_audio).data['expert_audio']
        return None

    def get_expert_name(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        section_expert = self._get_section_expert(request)
        if section_expert:
            reading_audio = obj.expert_audios.filter(expert=section_expert).first()
            if reading_audio:
                return reading_audio.expert.expert_name
        default_audio = obj.expert_audios.filter(default=True).first()
        if default_audio:
            return default_audio.expert.expert_name
        return None

    def get_coloring_image_url(self, obj):
        """Get the coloring template image URL with full absolute path"""
        if obj.coloring_image_url:
            request = self.context.get("request")
            url = obj.coloring_image_url.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_submitted_coloring_image_url(self, obj):
        """Get the submitted colored image URL (student's artwork)"""
        if obj.submitted_coloring_image_url:
            request = self.context.get("request")
            url = obj.submitted_coloring_image_url.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_quiz_status(self, obj):
        """
        Get per-user quiz status from UserReadingProgress if available,
        otherwise return the default status from ReadingContent.
        """
        request = self.context.get("request")
        assignment = self.context.get("assignment")
        
        if request and hasattr(request, "user") and hasattr(request.user, "student") and assignment:
            try:
                from praccel.assignment.models import UserReadingProgress
                progress = UserReadingProgress.objects.filter(
                    user=request.user.student,  # FK to Student, not User
                    assignment=assignment,
                    reading_content=obj
                ).first()
                if progress:
                    return progress.quiz_status
            except Exception:
                pass
        
        # Fallback to default status from ReadingContent
        return obj.quiz_status

    def get_coloring_status(self, obj):
        """
        Get per-user coloring status from UserReadingProgress if available,
        otherwise return the default status from ReadingContent.
        """
        request = self.context.get("request")
        assignment = self.context.get("assignment")
        
        if request and hasattr(request, "user") and hasattr(request.user, "student") and assignment:
            try:
                from praccel.assignment.models import UserReadingProgress
                progress = UserReadingProgress.objects.filter(
                    user=request.user.student,  # FK to Student, not User
                    assignment=assignment,
                    reading_content=obj
                ).first()
                if progress:
                    return progress.coloring_status
            except Exception:
                pass
        
        # Fallback to default status from ReadingContent
        return obj.coloring_status

    def to_representation(self, instance):
        """
        Override to filter translations based on user preferences.
        Shows only English explanation and selected language translations.
        """
        data = super().to_representation(instance)
        request = self.context.get('request')
        
        # Only filter if request is available and user is authenticated
        if request and hasattr(request, 'user') and request.user.is_authenticated:
            try:
                from praccel.users.models import UserPreferences
                prefs = UserPreferences.objects.get(user=request.user)
                
                # Always show English explanation
                # But filter translations based on user preferences
                
                # Remove Kannada translations and explanations if not enabled
                if not prefs.show_kannada_meanings:
                    data.pop('content_translation_kannada', None)
                    data.pop('content_translation_kannada_linebreaks', None)
                    data.pop('explanation_of_content_kannada', None)
                    data.pop('explanation_of_content_kannada_linebreaks', None)
                
                # Remove Marathi translations and explanations if not enabled
                if not prefs.show_marathi_meanings:
                    data.pop('content_translation_marathi', None)
                    data.pop('content_translation_marathi_linebreaks', None)
                    data.pop('explanation_of_content_marathi', None)
                    data.pop('explanation_of_content_marathi_linebreaks', None)
                
                # Remove Urdu translations and explanations if not enabled
                if not prefs.show_urdu_meanings:
                    data.pop('content_translation_urdu', None)
                    data.pop('content_translation_urdu_linebreaks', None)
                    data.pop('explanation_of_content_urdu', None)
                    data.pop('explanation_of_content_urdu_linebreaks', None)
                
                # Remove Hindi translations and explanations if not enabled
                if not prefs.show_hindi_meanings:
                    data.pop('content_translation_hindi', None)
                    data.pop('content_translation_hindi_linebreaks', None)
                    data.pop('explanation_of_content_hindi', None)
                    data.pop('explanation_of_content_hindi_linebreaks', None)
            except Exception:
                # If there's any error, return unfiltered data (preserve existing behavior)
                pass
        
        return data

    class Meta:
        model = ReadingContent
        list_serializer_class = FilteredListSerializer
        fields = [
            "id",
            "title",
            "content",
            "line_breaks",
            "bold_word_indices",
            "lp_word_indices",
            "hp_word_indices",
            "page_number",
            "expert_audio",
            "expert_name",
            "sequence_number",
            "words",
            "content_images",
            "meanings",
            "timed_transcript",
            "explanation",
            "explanation_line_breaks",
            "explanation_of_content_kannada",
            "explanation_of_content_kannada_linebreaks",
            "explanation_of_content_marathi",
            "explanation_of_content_marathi_linebreaks",
            "explanation_of_content_urdu",
            "explanation_of_content_urdu_linebreaks",
            "explanation_of_content_hindi",
            "explanation_of_content_hindi_linebreaks",
            "content_translation_marathi",
            "content_translation_marathi_linebreaks",
            "content_translation_kannada",
            "content_translation_kannada_linebreaks",
            "content_translation_urdu",
            "content_translation_urdu_linebreaks",
            "content_translation_hindi",
            "content_translation_hindi_linebreaks",
            "quiz_status",
            "coloring_status",
            "coloring_image_url",
            "submitted_coloring_image_url",
        ]


class ReadingContentWordsMappingSerializer(serializers.ModelSerializer):
    word_content = serializers.SerializerMethodField()

    def get_word_content(self, obj):
        # print("\nDEBUG ReadingContentWordsMappingSerializer.get_word_content:")
        # print(f"Initial context: {self.context}")
        context = self.context.copy()

        # If we don't have section in context but have student, add section
        if "section" not in context and "student" in context:
            student = context["student"]
            # print(f"Found student in context: {student}")
            context["section"] = student.section
            # print(f"Added section to context: {context['section']}")
        elif "section" not in context and self.context.get("request"):
            request = self.context["request"]
            # print(f"Found request in context: {request}")
            if hasattr(request.user, "student"):
                context["section"] = request.user.student.section
                # print(f"Added section from request.user.student: {context['section']}")

        # print(f"Final context being passed to WordContentSerializer: {context}")
        return WordContentSerializer(obj.word_content, context=context).data

    class Meta:
        model = ReadingContentWordsMapping
        fields = ["word_content", "index"]


class QuizQuestionOptionSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    
    class Meta:
        model = QuizQuestionOption
        fields = ["id", "option_index", "text", "explanation", "image", "is_correct"]
    
    def get_image(self, obj):
        """Return absolute URL to option image if it exists"""
        if obj.image:
            request = self.context.get("request")
            url = obj.image.url
            return request.build_absolute_uri(url) if request else url
        return None


class QuizQuestionSerializer(serializers.ModelSerializer):
    options = QuizQuestionOptionSerializer(many=True)

    class Meta:
        model = QuizQuestion
        fields = ["id", "question_number", "question_type", "question_subtype", "text", "hint", "tip_text", "tip_image", "options", "image"]


class AssignmentSerializer(serializers.ModelSerializer):
    given_date = serializers.DateTimeField(format="%d %b %Y")
    reading_contents = ReadingContentSerializer(many=True)
    read = serializers.SerializerMethodField()
    scores = serializers.ListField(read_only=True)
    student_status = serializers.CharField(read_only=True)
    max_allowed_attempt_counts = serializers.SerializerMethodField()
    attempt_count = serializers.IntegerField(read_only=True)  # include this field from viewset annotation

    def get_max_allowed_attempt_counts(self, assignment):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            return request.user.max_attempts
        return 2

    def get_read(self, assignment):
        user = None
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            user = request.user
        reading_content = assignment.student_wise_reading_contents.filter(
            student__user=user
        ).first()
        return reading_content.saw if reading_content else False

    def to_representation(self, instance):
        assignment_data = super().to_representation(instance)

        # NOTE:🟢 Convert standard_name (int) to string safely
        if assignment_data.get("standard_name") is not None:
            assignment_data["standard_name"] = str(assignment_data["standard_name"])

        request = self.context.get("request")
        if request and hasattr(request, "user") and hasattr(request.user, "student"):
            # replace value if annotated
            if "attempt_count" in assignment_data:
                assignment_data["submitted_counts"] = assignment_data["attempt_count"]

            # Pass assignment to context so ReadingContentSerializer can fetch per-user status
            context_with_assignment = self.context.copy()
            context_with_assignment['assignment'] = instance
            reading_contents_data = ReadingContentSerializer(
                instance.reading_contents.filter(
                    reading_content_for_assignments_or_students__student=request.user.student,
                    reading_content_for_assignments_or_students__assignment_id=instance.id,
                ),
                many=True,
                context=context_with_assignment,
            ).data
            for reading_content in reading_contents_data:
                questions = QuizQuestion.objects.filter(
                    reading_content_id=reading_content["id"]
                )
                questions_data = QuizQuestionSerializer(
                    questions, many=True, context=self.context
                ).data
                reading_content["quiz_questions"] = questions_data

            assignment_data["reading_contents"] = reading_contents_data

        return assignment_data

    class Meta:
        model = Assignment
        fields = [
            "id",
            "code",
            "type",
            "given_date",
            "submitted_counts",
            "students_counts",
            "status",
            "student_status",
            "reading_contents",
            "read",
            "scores",
            "standard_name",
            "section_name",
            "max_allowed_attempt_counts",
            "attempt_count"
        ]


class StandardWiseAssignmentSerializer(serializers.ModelSerializer):
    standard_section = serializers.CharField()
    assignments = AssignmentSerializer(source="section_assignments", many=True)

    class Meta:
        model = Assignment
        fields = ["standard_section", "assignments"]
        read_only_fields = ["standard_section"]


class StudentReadingContentMapSerializer(serializers.ModelSerializer):
    student = StudentSerializer()
    reading_content = ReadingContentSerializer()
    is_submitted = serializers.BooleanField()
    max_allowed_attempt_counts = serializers.SerializerMethodField()

    def get_max_allowed_attempt_counts(self, obj):
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            return request.user.max_attempts
        return 5

    class Meta:
        model = StudentReadingContentMap
        fields = [
            "student",
            "reading_content",
            "is_submitted",
            "max_allowed_attempt_counts",
        ]


class SubmittedRecordingsSerializer(serializers.ModelSerializer):
    misspelled_words = serializers.SerializerMethodField()

    def get_misspelled_words(self, obj):
        # print("\nDEBUG SubmittedRecordingsSerializer.get_misspelled_words:")
        # print(f"Context received: {self.context}")
        # print(f"Student from context: {self.context.get('student')}")

        return ReadingContentWordsMappingSerializer(
            obj.misspelled_words.all(), many=True, context=self.context
        ).data

    class Meta:
        model = SubmittedRecordings
        fields = [
            "id",
            "assignment",
            "reading_content",
            "content",
            "student",
            "recording",
            "is_submitted",
            "misspelled_words",
            "review",
            "score",
            "listened_to_expert",
            "audio_duration",
        ]
        read_only_fields = ["id", "content"]


class SubmittedRecordingsReviewSerializer(serializers.ModelSerializer):
    assignment = serializers.StringRelatedField()
    reading_content = serializers.StringRelatedField()
    review_given_date = serializers.DateTimeField(format="%d %b %Y")

    class Meta:
        model = SubmittedRecordings
        fields = [
            "id",
            "assignment",
            "reading_content",
            "review",
            "review_given_date",
        ]

class ReadingContentTranslationsSerializer(serializers.ModelSerializer):
    """
    Serializer for translations and meanings - returns Marathi and Kannada translations
    of a reading content with their respective line breaks and meaning mappings.
    """
    translations = serializers.SerializerMethodField()
    meanings = ReadingContentMeaningMappingSerializer(
        source='meaning_mappings', many=True, read_only=True
    )

    def get_translations(self, obj):
        """Return available translations with their metadata."""
        translations = {}
        
        # Marathi translation
        if obj.content_translation_marathi:
            translations['marathi'] = {
                'text': obj.content_translation_marathi,
                'line_breaks': obj.content_translation_marathi_linebreaks,
            }
        
        # Kannada translation
        if obj.content_translation_kannada:
            translations['kannada'] = {
                'text': obj.content_translation_kannada,
                'line_breaks': obj.content_translation_kannada_linebreaks,
            }
        
        return translations

    class Meta:
        model = ReadingContent
        fields = [
            'id',
            'title',
            'translations',
            'meanings',
        ]
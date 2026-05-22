
from django.db.models import Case, IntegerField, Max, Prefetch, When
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from praccel.assignment.models import (
    Expert,
)
from praccel.school.models import (
    Textbook,
    TextbookChapter,
)


def get_simplified_type(type_str):
    """Simplifies part of speech types like 'noun1', 'verb1' into 'noun' ,'verb'"""
    if type_str.startswith("noun"):
        return "noun"
    if type_str.startswith("verb"):
        return "verb"
    # Add other rules here if needed, e.g., for 'hetero'
    if type_str.startswith("hetero"):
        return "heteronym"
    return type_str


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_textbook_classroom(request):
    try:
        user = request.user
        student = getattr(request.user, "student", None)
        teacher = getattr(request.user, "teacher", None)
        if not student and not teacher:
            return Response(
                {"error": "User must be a student or a teacher."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # if request.user.textbook_model_reading != True:
        #     return Response({"message": "Textbook reading is disabled for this user."}, status=status.HTTP_403_FORBIDDEN)
        if student:
            if not student.school_branch or not student.school_branch.state:
                return Response(
                    {"error": "Student is missing school branch or state information."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if student.school_branch.state.name.lower() != "karnataka":
                return Response(
                    {"error": "Feature is yet to be released in your state."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        textbook_id = request.GET.get("textbook_id")
        chapter_id = request.GET.get("chapter_id")
        page_number = request.GET.get("page_number")
        if not textbook_id or not chapter_id:
            return Response(
                {"error": "textbook_id and chapter_id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            textbook = Textbook.objects.get(id=textbook_id)
        except Textbook.DoesNotExist:
            return Response(
                {"error": "Textbook not found."}, status=status.HTTP_404_NOT_FOUND
            )

        try:
            chapter = textbook.chapters.get(id=chapter_id)
        except TextbookChapter.DoesNotExist:
            return Response(
                {"error": "Chapter not found for this textbook."},
                status=status.HTTP_404_NOT_FOUND,
            )

        contents = chapter.reading_contents.filter(textbook_listening=False).order_by(
            "sequence_number"
        )
        first_page = contents.first().page_number if contents.exists() else None
        # print(contents.last())
        last_page = contents.aggregate(max_page=Max("page_number"))["max_page"]

        if page_number is not None:
            contents = contents.filter(page_number=page_number)
            # print(contents)
        section_expert = Expert.objects.filter(expert_name="AI").first()
        reading_contents_data = []
        for content in contents:
            # Get expert audio
            reading_audio = (
                content.expert_audios.filter(expert=section_expert).first()
                if section_expert
                else "AI"
            )
            if not reading_audio:
                reading_audio = content.expert_audios.filter(default=True).first()

            expert_audio_url = (
                reading_audio.expert_audio.url
                if reading_audio and reading_audio.expert_audio
                else None
            )
            expert_name = (
                reading_audio.expert.expert_name
                if reading_audio and reading_audio.expert
                else None
            )

            words = []
            for word in content.words.all():
                # Try to get expert-specific audio first
                word_audio = (
                    word.expert_audios.filter(expert=section_expert).first()
                    if section_expert
                    else None
                )

                # Fallback to default audio
                if not word_audio:
                    word_audio = word.expert_audios.filter(default=True).first()

                word_expert_audio_url = (
                    word_audio.expert_audio.url
                    if word_audio and word_audio.expert_audio
                    else None
                )

                words.append(
                    {"id": word.id, "word": word.word, "audio": word_expert_audio_url}
                )

            content_images = []
            for img in content.content_images.all():
                content_images.append(
                    {"id": img.id, "image_url": img.image.url if img.image else None}
                )

            meanings = []
            for mapping in content.meaning_mappings.select_related("meaning").all():
                meaning_obj = mapping.meaning
                meanings.append(
                    {
                        "id": meaning_obj.id,
                        "word_phrase": meaning_obj.word_phrase,
                        "type": get_simplified_type(meaning_obj.type),
                        "generic_meaning": meaning_obj.generic_meaning,
                        "root_word": meaning_obj.root_word,
                        "media_url": meaning_obj.media.url
                        if meaning_obj.media
                        else None,
                        "example": meaning_obj.example,
                        "passage_meaning": mapping.passage_meaning,
                    }
                )

            reading_contents_data.append(
                {
                    "id": content.id,
                    "title": content.title,
                    "content": content.content,
                    "line_breaks": content.line_breaks,
                    "bold_word_indices": content.bold_word_indices,
                    "lp_word_indices": content.lp_word_indices,
                    "hp_word_indices": content.hp_word_indices,
                    "pause_word_indices": content.pause_word_indices,
                    "page_number": content.page_number,
                    "expert_audio": expert_audio_url,
                    "expert_name": expert_name,
                    "sequence_number": content.sequence_number,
                    "words": words,
                    "content_images": content_images,
                    "meanings": meanings,
                }
            )
        # print(serialized_contents)
        return Response(
            {
                "textbook": {
                    "id": textbook.id,
                    "name": textbook.name,
                },
                "chapter": {
                    "id": chapter.id,
                    "title": chapter.title,
                    "type": chapter.type,
                },
                "page_number": page_number,
                "first_page": first_page,
                "last_page": last_page,
                "enable_pause_word": user.enable_pause_word,
                "enable_lp_word": user.enable_lp_word,
                "enable_hp_word": user.enable_hp_word,
                "enable_bold_word": user.enable_bold_word,
                "reading_contents": reading_contents_data,
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

import logging
from itertools import groupby
from operator import itemgetter

from django.db.models import Count, Max, Min, Prefetch, Q
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from praccel.assignment.models import (
    ReadingContent, ReadingContentAudios, ReadingContentMeaningMapping,
    ReadingContentWordsMapping,
    WordContent, WordContentAudios, PartsOfSpeechDetail,
)
from praccel.classroom.api.v2.serializers import TextbookSerializer, PartsOfSpeechDetailSerializer
from praccel.classroom.models import GameVehicle, VehicleVariant
from praccel.school.models import TextbookChapter, ChapterHeading, MatchAnswer, Question
from praccel.classroom.serializers import ChapterHeadingSerializer, QuestionSerializer
from praccel.feedbacks.models import HelpfulFeedback
from praccel.utils.azure_parser import parse_azure_response

# It's good practice to set up a logger for your module
logger = logging.getLogger(__name__)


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
def get_textbook_options(request):
    """
    Optimized API to get textbook options for a user from their TextbookHelpProfile.
    Returns textbook_id, name, and display_name.
    """
    try:
        user = request.user

        # Use .values() to fetch only the required fields from the database.
        # This is more efficient than loading full model objects.
        textbooks_qs = user.textbook_help_profile.textbooks.values(
            "id", "display_name", "name"
        )

        # Map the dictionary keys to match your required response structure
        textbook_options = [
            {
                "textbook_id": tb["id"],
                "display_name": tb["display_name"],
                "textbook_name": tb["name"],
            }
            for tb in textbooks_qs
        ]

        if not textbook_options:
            return Response(
                {"error": "No textbooks found in your textbook help profile."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {"data": textbook_options, "message": "Textbook Options"},
            status=status.HTTP_200_OK,
        )

    except AttributeError:
        # This specific exception handles cases where the user might not
        # have the 'textbook_help_profile' related object.
        return Response(
            {"error": "User does not have a textbook help profile."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except Exception as e:
        logger.error(
            f"Error in get_textbook_options for user {request.user.id}: {e}",
            exc_info=True,
        )
        return Response(
            {"error": "An unexpected error occurred.", "details": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_textbook_with_chapters(request):
    """
    Optimized API to get textbook(s) with chapters and page info
    from the user's TextbookHelpProfile.

    Query Parameters:
        - textbook_id (optional): If provided, returns only that specific textbook.
    """
    try:
        user = request.user

        # Step 1: Get the base QuerySet from the user's profile
        # We need full objects (not .values()) for the serializer to get
        # related chapters.
        # .prefetch_related("chapters") is ESSENTIAL to prevent N+1 queries.
        try:
            textbooks_qs = user.textbook_help_profile.textbooks.prefetch_related(
                "chapters"
            ).select_related("standard")
        except AttributeError:
            # Handles case where user has no textbook_help_profile
            return Response(
                {"error": "User does not have a textbook help profile."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Step 2: Handle optional single textbook filtering
        textbook_id = request.query_params.get("textbook_id")
        if textbook_id:
            try:
                textbook_id = int(textbook_id)
                textbooks_qs = textbooks_qs.filter(id=textbook_id)
                if not textbooks_qs.exists():
                    return Response(
                        {
                            "error": "You don't have access to this textbook or it doesn't exist."
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )
            except (ValueError, TypeError):
                return Response(
                    {"error": "Invalid textbook_id parameter."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Step 3: Check if any textbooks were found
        if not textbooks_qs.exists():
            return Response(
                {"data": [], "message": "No textbooks found in your help profile."},
                status=status.HTTP_200_OK,
            )

        # Step 4: Get all first/last page numbers in a single, efficient query.
        # This will now work because textbooks_qs is a proper QuerySet.
        chapter_pages_qs = (
            ReadingContent.objects.filter(textbook_chapter__textbook__in=textbooks_qs)
            .values("textbook_chapter_id")
            .annotate(first_page=Min("page_number"), last_page=Max("page_number"))
        )

        # Create a lookup dictionary for fast access
        pages_by_chapter_id = {
            item["textbook_chapter_id"]: {
                "first": item["first_page"],
                "last": item["last_page"],
            }
            for item in chapter_pages_qs
        }

        # Step 5: Serialize all textbooks at once.
        # This works efficiently because we used .prefetch_related("chapters").
        all_textbooks_data = TextbookSerializer(textbooks_qs, many=True).data

        # Create a lookup dictionary for serialized textbooks for fast access
        textbooks_by_id = {tb["id"]: tb for tb in all_textbooks_data}

        # Step 6: Inject page information into the serialized data
        for textbook_data in textbooks_by_id.values():
            for chapter in textbook_data.get("chapters", []):
                page_info = pages_by_chapter_id.get(chapter["id"])
                chapter["first_page"] = page_info.get("first") if page_info else None
                chapter["last_page"] = page_info.get("last") if page_info else None

        # Step 7: Return response based on request
        if textbook_id:
            # If a specific textbook was requested, return only that one
            return Response(
                {"textbook": textbooks_by_id.get(textbook_id)},
                status=status.HTTP_200_OK,
            )
        else:
            # Otherwise, return the full list of textbooks
            return Response(
                {
                    "data": {"textbooks": list(textbooks_by_id.values())},
                    "message": "All textbooks with chapters",
                },
                status=status.HTTP_200_OK,
            )

    except Exception as e:
        logger.error(
            f"Error in get_textbook_with_chapters for user {request.user.id}: {e}",
            exc_info=True,
        )
        return Response(
            {"error": "An unexpected error occurred.", "details": str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_textbook_contents_per_page(request):
    try:
        user = request.user
        textbook_id = request.GET.get("textbook_id")
        chapter_id = request.GET.get("chapter_id")
        page_number = request.GET.get("page_number")

        # Fetch user preferences for translation filtering
        user_preferences = None
        try:
            from praccel.users.models import UserPreferences
            user_preferences = UserPreferences.objects.get(user=user)
        except UserPreferences.DoesNotExist:
            # If preferences don't exist, create default ones showing all translations
            logger.info(f"Creating default UserPreferences for user {user.username}")
            try:
                user_preferences, created = UserPreferences.objects.get_or_create(
                    user=user,
                    defaults={
                        'show_kannada_meanings': True,
                        'show_marathi_meanings': True,
                        'show_urdu_meanings': True,
                        'show_hindi_meanings': True
                    }
                )
            except Exception as e:
                logger.warning(f"Could not create UserPreferences for {user.username}: {str(e)}")
                user_preferences = None
        except Exception as e:
            # Log unexpected errors instead of silently swallowing them
            logger.error(f"Error fetching UserPreferences for {user.username}: {str(e)}")

        if not textbook_id or not chapter_id:
            return Response(
                {"error": "textbook_id and chapter_id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            chapter = TextbookChapter.objects.select_related("textbook").get(
                id=chapter_id, textbook_id=textbook_id
            )
            textbook = chapter.textbook
        except TextbookChapter.DoesNotExist:
            return Response(
                {"error": "Textbook or Chapter not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # --- Handle missing profile safely ---
        expert = None
        try:
            if hasattr(user, "textbook_help_profile"):
                expert = getattr(user.textbook_help_profile, "expert", None)
        except Exception:
            expert = None  # Just to be safe

        # --- Optimized prefetch for all related data ---
        contents_queryset = (
            chapter.reading_contents.filter(type="textbook", active=True)
            .order_by("sub_chapter_number", "sequence_number")
            .prefetch_related(
                Prefetch(
                    "expert_audios",
                    queryset=ReadingContentAudios.objects.select_related("expert"),
                ),
                "content_images",
                Prefetch(
                    "meaning_mappings",
                    queryset=ReadingContentMeaningMapping.objects.select_related(
                        "meaning"
                    ),
                ),
                Prefetch(
                    "words",
                    queryset=WordContent.objects.order_by("id").prefetch_related(
                        Prefetch(
                            "expert_audios",
                            queryset=WordContentAudios.objects.select_related("expert"),
                        )
                    ),
                ),
            )
        )

        if page_number is not None:
            contents_queryset = contents_queryset.filter(page_number=page_number)

        # --- Build mapping lookup for all contents ---
        mapping_rows = (
            ReadingContentWordsMapping.objects.filter(
                reading_content__in=contents_queryset
            )
            .values("reading_content_id", "word_content_id", "index")
        )

        # { reading_content_id: [ (index, word_content_id), ... ] }
        mapping_lookup = {}
        for row in mapping_rows:
            rc_id = row["reading_content_id"]
            wc_id = row["word_content_id"]
            idx = row["index"]
            mapping_lookup.setdefault(rc_id, []).append((idx, wc_id))

        # sort by index
        for rc_id in mapping_lookup:
            mapping_lookup[rc_id].sort(key=lambda x: x[0])

        reading_content_feedback = (
            HelpfulFeedback.objects
            .filter(reading_content__in=contents_queryset)
            .values("reading_content_id")
            .annotate(
                helpful=Count("id", filter=Q(is_helpful=True)),
                not_helpful=Count("id", filter=Q(is_helpful=False)),
            )
        )

        # { reading_content_id: {helpful: X, not_helpful: Y} }
        reading_content_feedback_map = {
            row["reading_content_id"]: {
                "helpful": row["helpful"],
                "not_helpful": row["not_helpful"],
            }
            for row in reading_content_feedback
        }

        meaning_feedback = (
            HelpfulFeedback.objects
            .filter(
                meaning_mapping__reading_content__in=contents_queryset
            )
            .values("meaning_mapping_id")
            .annotate(
                helpful=Count("id", filter=Q(is_helpful=True)),
                not_helpful=Count("id", filter=Q(is_helpful=False)),
            )
        )

        # { meaning_mapping_id: {helpful: X, not_helpful: Y} }
        meaning_feedback_map = {
            row["meaning_mapping_id"]: {
                "helpful": row["helpful"],
                "not_helpful": row["not_helpful"],
            }
            for row in meaning_feedback
        }
        
        # --- Serialize contents manually ---
        all_contents_data = []
        questions_data = []
        for content in contents_queryset:
            # --- expert audio for passage ---
            all_audios = list(content.expert_audios.all())
            reading_audio = None
            if expert:
                reading_audio = next(
                    (a for a in all_audios if a.expert_id == expert.id), None
                )
            if not reading_audio:
                reading_audio = next((a for a in all_audios if a.default), None)

            expert_audio_url = (
                reading_audio.expert_audio.url
                if reading_audio and reading_audio.expert_audio
                else None
            )
            # only sending timed transcript for highlight_enabled
            if reading_audio and reading_audio.timed_transcript and content.highlight_enabled:
                timed_transcript = parse_azure_response(reading_audio.timed_transcript)
            else:
                timed_transcript = None

            expert_name = (
                reading_audio.expert.expert_name
                if reading_audio and reading_audio.expert
                else None
            )

            # --- words from mapping (correct ordering + duplicates) ---
            words = []
            mapping_list = mapping_lookup.get(content.id, [])
            word_objs = {w.id: w for w in content.words.all()}  # prefetched

            if mapping_list:
                for idx, wc_id in mapping_list:
                    word_obj = word_objs.get(wc_id)
                    if not word_obj:
                        continue  # skip missing words (rare)

                    # choose proper audio
                    all_word_audios = list(word_obj.expert_audios.all())
                    word_audio = None
                    if expert:
                        word_audio = next(
                            (a for a in all_word_audios if a.expert_id == expert.id),
                            None,
                        )
                    if not word_audio:
                        word_audio = next((a for a in all_word_audios if a.default), None)

                    word_audio_url = (
                        word_audio.expert_audio.url
                        if word_audio and word_audio.expert_audio
                        else None
                    )

                    words.append(
                        {
                            "id": word_obj.id,
                            "word": word_obj.word,
                            "audio": word_audio_url,
                            "index": idx,
                        }
                    )
            else:
                # fallback if no mapping rows
                for word in content.words.all():
                    all_word_audios = list(word.expert_audios.all())
                    word_audio = None
                    if expert:
                        word_audio = next(
                            (a for a in all_word_audios if a.expert_id == expert.id),
                            None,
                        )
                    if not word_audio:
                        word_audio = next((a for a in all_word_audios if a.default), None)

                    word_audio_url = (
                        word_audio.expert_audio.url
                        if word_audio and word_audio.expert_audio
                        else None
                    )
                    words.append(
                        {
                            "id": word.id,
                            "word": word.word,
                            "audio": word_audio_url,
                            "index": None,
                        }
                    )

            # --- content images (prefetched) ---
            content_images = [
                {
                    "id": img.id,
                    "image_url": img.high_resolution.url
                    if img.high_resolution
                    else None,
                }
                for img in content.content_images.all()
            ]

            # --- meanings (prefetched) ---
            meanings = []
            for mapping in content.meaning_mappings.order_by("index"):
                meaning = mapping.meaning
                feedback = meaning_feedback_map.get(
                    mapping.id, {"helpful": 0, "not_helpful": 0}
                )
                meaning_data = {
                    "id": meaning.id,
                    "word_phrase": meaning.word_phrase,
                    "type": get_simplified_type(meaning.type),
                    "generic_meaning": meaning.generic_meaning,
                    "generic_meaning_translation": {
                        "generic_meaning_kannada": meaning.generic_meaning_kannada,
                        "generic_meaning_kannada_linebreaks": meaning.generic_meaning_kannada_linebreaks,
                        "generic_meaning_marathi": meaning.generic_meaning_marathi,
                        "generic_meaning_marathi_linebreaks": meaning.generic_meaning_marathi_linebreaks,
                        "generic_meaning_urdu": meaning.generic_meaning_urdu,
                        "generic_meaning_urdu_linebreaks": meaning.generic_meaning_urdu_linebreaks,
                        "generic_meaning_hindi": meaning.generic_meaning_hindi,
                        "generic_meaning_hindi_linebreaks": meaning.generic_meaning_hindi_linebreaks,
                    },
                    "passage_meaning": mapping.passage_meaning,
                    "passage_meaning_translation": {
                        "passage_meaning_kannada": mapping.passage_meaning_kannada,
                        "passage_meaning_marathi": mapping.passage_meaning_marathi,
                        "passage_meaning_urdu": mapping.passage_meaning_urdu,
                        "passage_meaning_hindi": mapping.passage_meaning_hindi,
                    },
                    "media_url": meaning.media.url if meaning.media else None,
                    "feedback": {
                        "helpful": feedback["helpful"],
                        "not_helpful": feedback["not_helpful"],
                    },
                }
                
                # Filter based on user preferences
                if user_preferences:
                    if not user_preferences.show_kannada_meanings:
                        meaning_data["generic_meaning_translation"]["generic_meaning_kannada"] = None
                        meaning_data["generic_meaning_translation"]["generic_meaning_kannada_linebreaks"] = None
                        meaning_data["passage_meaning_translation"]["passage_meaning_kannada"] = None
                    if not user_preferences.show_marathi_meanings:
                        meaning_data["generic_meaning_translation"]["generic_meaning_marathi"] = None
                        meaning_data["generic_meaning_translation"]["generic_meaning_marathi_linebreaks"] = None
                        meaning_data["passage_meaning_translation"]["passage_meaning_marathi"] = None
                    if not user_preferences.show_urdu_meanings:
                        meaning_data["generic_meaning_translation"]["generic_meaning_urdu"] = None
                        meaning_data["generic_meaning_translation"]["generic_meaning_urdu_linebreaks"] = None
                        meaning_data["passage_meaning_translation"]["passage_meaning_urdu"] = None
                    if not user_preferences.show_hindi_meanings:
                        meaning_data["generic_meaning_translation"]["generic_meaning_hindi"] = None
                        meaning_data["generic_meaning_translation"]["generic_meaning_hindi_linebreaks"] = None
                        meaning_data["passage_meaning_translation"]["passage_meaning_hindi"] = None
                
                meanings.append(meaning_data)
            explanation_feedback = reading_content_feedback_map.get(
                content.id, {"helpful": 0, "not_helpful": 0}
            )
            
            # Build content data dictionary
            content_data = {
                "id": content.id,
                "title": content.title,
                "content": content.content,
                "content_translation": {
                    "content_translation_kannada": content.content_translation_kannada,
                    "content_translation_kannada_linebreaks": content.content_translation_kannada_linebreaks,
                    "content_translation_marathi": content.content_translation_marathi,
                    "content_translation_marathi_linebreaks": content.content_translation_marathi_linebreaks,
                    "content_translation_urdu": content.content_translation_urdu,
                    "content_translation_urdu_linebreaks": content.content_translation_urdu_linebreaks,
                    "content_translation_hindi": content.content_translation_hindi,
                    "content_translation_hindi_linebreaks": content.content_translation_hindi_linebreaks,
                },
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
                "sub_chapter_number": content.sub_chapter_number,
                "sub_chapter_name": content.sub_chapter_name,
                "italics_indices": content.italics_indices,
                "explanation": content.explanation,
                "explanation_line_breaks": content.explanation_line_breaks,
                "explanation_translation": {
                    "explanation_of_content_kannada": content.explanation_of_content_kannada,
                    "explanation_of_content_kannada_linebreaks": content.explanation_of_content_kannada_linebreaks,
                    "explanation_of_content_marathi": content.explanation_of_content_marathi,
                    "explanation_of_content_marathi_linebreaks": content.explanation_of_content_marathi_linebreaks,
                    "explanation_of_content_urdu": content.explanation_of_content_urdu,
                    "explanation_of_content_urdu_linebreaks": content.explanation_of_content_urdu_linebreaks,
                    "explanation_of_content_hindi": content.explanation_of_content_hindi,
                    "explanation_of_content_hindi_linebreaks": content.explanation_of_content_hindi_linebreaks,
                },
                "explanation_feedback": {
                    "helpful": explanation_feedback["helpful"],
                    "not_helpful": explanation_feedback["not_helpful"],
                },
                "questions": questions_data,
                "timed_transcript": timed_transcript,
            }
            
            # Filter content translation fields based on user preferences (consistent with meanings)
            if user_preferences:
                if not user_preferences.show_kannada_meanings:
                    content_data["content_translation"]["content_translation_kannada"] = None
                    content_data["content_translation"]["content_translation_kannada_linebreaks"] = None
                    content_data["explanation_translation"]["explanation_of_content_kannada"] = None
                    content_data["explanation_translation"]["explanation_of_content_kannada_linebreaks"] = None
                if not user_preferences.show_marathi_meanings:
                    content_data["content_translation"]["content_translation_marathi"] = None
                    content_data["content_translation"]["content_translation_marathi_linebreaks"] = None
                    content_data["explanation_translation"]["explanation_of_content_marathi"] = None
                    content_data["explanation_translation"]["explanation_of_content_marathi_linebreaks"] = None
                if not user_preferences.show_urdu_meanings:
                    content_data["content_translation"]["content_translation_urdu"] = None
                    content_data["content_translation"]["content_translation_urdu_linebreaks"] = None
                    content_data["explanation_translation"]["explanation_of_content_urdu"] = None
                    content_data["explanation_translation"]["explanation_of_content_urdu_linebreaks"] = None
                if not user_preferences.show_hindi_meanings:
                    content_data["content_translation"]["content_translation_hindi"] = None
                    content_data["content_translation"]["content_translation_hindi_linebreaks"] = None
                    content_data["explanation_translation"]["explanation_of_content_hindi"] = None
                    content_data["explanation_translation"]["explanation_of_content_hindi_linebreaks"] = None
            
            all_contents_data.append(content_data)

        # --- Group contents by sub_chapter ---
        sub_chapters = []
        for sub_chapter_number, group in groupby(
            all_contents_data, key=itemgetter("sub_chapter_number")
        ):
            group_list = list(group)
            sub_chapter_name = (
                group_list[0]["sub_chapter_name"] if group_list else "Unnamed Sub Chapter"
            )
            sub_chapters.append(
                {
                    "sub_chapter_number": sub_chapter_number,
                    "sub_chapter_name": sub_chapter_name,
                    "reading_contents": group_list,
                }
            )

        # --- Final response ---
        return Response(
            {
                "status": "success",
                "message": "",
                "errors": [],
                "data": {
                    "textbook": {"id": textbook.id, "name": textbook.name},
                    "chapter": {
                        "id": chapter.id,
                        "title": chapter.title,
                        "type": chapter.type,
                    },
                    "enable_pause_word": user.enable_pause_word,
                    "enable_lp_word": user.enable_lp_word,
                    "enable_hp_word": user.enable_hp_word,
                    "enable_bold_word": user.enable_bold_word,
                    "sub_chapters": sub_chapters,
                },
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logging.error(f"Error in get_textbook_contents_per_page: {e}", exc_info=True)
        return Response(
            {"error": "An unexpected error occurred."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_parts_of_speech_detail(request):

    try:
        # Get the parts_of_speech_choices parameter from query string
        parts_of_speech_input = request.GET.get("parts_of_speech_choices", "").strip()

        if not parts_of_speech_input:
            return Response(
                {
                    "error": "Missing required parameter: 'parts_of_speech_choices'.",
                    "message": "Please provide a valid part of speech type (e.g., 'noun', 'verb', 'pronoun').",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Try to find matching part of speech with various number suffixes
        pos_detail = None
        actual_type = None
        
        # First try exact match
        pos_detail = PartsOfSpeechDetail.objects.filter(
            part_of_speech_type=parts_of_speech_input, is_active=True
        ).first()
        
        if pos_detail:
            actual_type = parts_of_speech_input
        else:
            # Try with number suffixes (1, 2, 3, etc.)
            for i in range(1, 10):
                variant = f"{parts_of_speech_input}{i}"
                pos_detail = PartsOfSpeechDetail.objects.filter(
                    part_of_speech_type=variant, is_active=True
                ).first()
                if pos_detail:
                    actual_type = parts_of_speech_input  # Return base name without number
                    break

        if not pos_detail:
            return Response(
                {
                    "error": f"No content found for part of speech: '{parts_of_speech_input}'.",
                    "parts_of_speech_choices": parts_of_speech_input,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # Serialize the parts of speech detail using the PartsOfSpeechDetailSerializer
        serializer = PartsOfSpeechDetailSerializer(
            pos_detail, context={"request": request}
        )

        return Response(
            {
                "parts_of_speech_choices": actual_type,
                "data": serializer.data,
            },
            status=status.HTTP_200_OK,
        )

    except Exception as e:
        logger.error(
            f"Error in get_parts_of_speech_detail: {e}", exc_info=True
        )
        return Response(
            {"error": "An unexpected error occurred while retrieving parts of speech details."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

# ============================================================================
# TEXTBOOK Q&A API ENDPOINTS
# ============================================================================


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_chapter_questions(request):
    """
    GET /api/v2/textbooks/questions/?chapter_id=<chapter_id>

    Returns the full Q&A hierarchy for a chapter:
      Chapter → Headings → Subheadings → Questions (with child data)

    Required query params:
      - chapter_id : integer (required)

    Optional query params:
      - question_type : qa | fill | mcq | tf | match | image_exp
      - difficulty    : easy | medium | hard
      - marks_min     : integer
      - marks_max     : integer
    """
    VALID_QUESTION_TYPES = {"qa", "fill", "mcq", "tf", "match", "image_exp"}
    VALID_DIFFICULTIES = {"easy", "medium", "hard"}

    try:
        # ── 0. Get chapter_id from query parameters ──────────────────────
        chapter_id = request.query_params.get("chapter_id")
        
        if not chapter_id:
            return Response(
                {"status": "error", "message": "Missing required parameter: chapter_id"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        try:
            chapter_id = int(chapter_id)
        except (ValueError, TypeError):
            return Response(
                {"status": "error", "message": "chapter_id must be a valid integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── 1. Validate chapter exists ───────────────────────────────────
        try:
            chapter = TextbookChapter.objects.get(pk=chapter_id)
        except TextbookChapter.DoesNotExist:
            return Response(
                {"status": "error", "message": "Chapter not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # ── 2. Build question-level filters ──────────────────────────────
        question_filters = {"chapter_id": chapter_id}

        question_type = request.query_params.get("question_type")
        if question_type:
            if question_type not in VALID_QUESTION_TYPES:
                return Response(
                    {"status": "error", "message": f"Invalid question_type. Valid values: {sorted(VALID_QUESTION_TYPES)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            question_filters["question_type"] = question_type

        difficulty = request.query_params.get("difficulty")
        if difficulty:
            if difficulty not in VALID_DIFFICULTIES:
                return Response(
                    {"status": "error", "message": f"Invalid difficulty. Valid values: {sorted(VALID_DIFFICULTIES)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            question_filters["difficulty"] = difficulty

        marks_min = request.query_params.get("marks_min")
        if marks_min:
            question_filters["marks__gte"] = int(marks_min)

        marks_max = request.query_params.get("marks_max")
        if marks_max:
            question_filters["marks__lte"] = int(marks_max)

        # ── 3. Filtered question queryset used in Prefetch ────────────────
        filtered_questions = (
            Question.objects
            .filter(**question_filters)
            .prefetch_related(
                "options",
                "images",
                "answer_images",
                "match_left_items",
                "match_right_items",
                Prefetch(
                    "match_answers",
                    queryset=MatchAnswer.objects.select_related("left_item", "right_item"),
                ),
                "subquestions",  # NEW: Include sub-questions for subquestion type
            )
            .order_by("question_number")
        )

        # ── 4. Fetch headings with fully filtered nested structure ─────────
        headings = (
            ChapterHeading.objects
            .filter(chapter_id=chapter_id)
            .prefetch_related(
                Prefetch("subheadings__questions", queryset=filtered_questions),
            )
            .order_by("order")
        )

        if not headings.exists():
            return Response(
                {
                    "status": "success",
                    "message": "No headings found for this chapter.",
                    "data": {"chapter_id": chapter_id, "headings": []},
                    "meta": {"heading_count": 0, "question_count": 0},
                },
                status=status.HTTP_200_OK,
            )

        serializer = ChapterHeadingSerializer(
            headings, many=True, context={"request": request}
        )
        serialized = serializer.data

        total_questions = sum(
            len(sub["questions"])
            for heading in serialized
            for sub in heading["subheadings"]
        )

        return Response(
            {
                "status": "success",
                "data": {
                    "chapter_id": chapter_id,
                    "chapter_title": chapter.title,
                    "headings": serialized,
                },
                "meta": {
                    "heading_count": len(serialized),
                    "question_count": total_questions,
                    "filters_applied": {
                        k: v for k, v in {
                            "question_type": question_type,
                            "difficulty": difficulty,
                            "marks_min": marks_min,
                            "marks_max": marks_max,
                        }.items() if v is not None
                    },
                },
            },
            status=status.HTTP_200_OK,
        )

    except ValueError as e:
        return Response(
            {"status": "error", "message": f"Invalid filter parameter: {e}"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except Exception as e:
        logger.error(f"Error in get_chapter_questions: {e}", exc_info=True)
        return Response(
            {"status": "error", "message": "An unexpected error occurred."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_question_detail(request, question_id):
    """
    GET /api/v2/textbooks/questions/<question_id>/

    Returns a single question with all its child data
    (options, question images, match items, answer images).
    """
    try:
        question = (
            Question.objects
            .prefetch_related(
                "options",
                "images",
                "answer_images",
                "answer_videos",
                "match_left_items",
                "match_right_items",
                Prefetch(
                    "match_answers",
                    queryset=MatchAnswer.objects.select_related("left_item", "right_item"),
                ),
                "grid_rows__cells",
            )
            .get(pk=question_id)
        )

        serializer = QuestionSerializer(question, context={"request": request})
        return Response(
            {"status": "success", "data": serializer.data},
            status=status.HTTP_200_OK,
        )

    except Question.DoesNotExist:
        return Response(
            {"status": "error", "message": "Question not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except Exception as e:
        logger.error(f"Error in get_question_detail: {e}", exc_info=True)
        return Response(
            {"status": "error", "message": "An unexpected error occurred."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def search_questions(request):
    """
    GET /api/v2/textbooks/questions/search/

    Flat search across all chapters.

    Query params:
      - q             : search term (question_text, answer_text, hint)
      - chapter_id    : limit to one chapter
      - question_type : qa | fill | mcq | tf | match | image_exp
      - difficulty    : easy | medium | hard
      - marks_min     : integer
      - marks_max     : integer
    """
    VALID_QUESTION_TYPES = {"qa", "fill", "mcq", "tf", "match", "image_exp"}
    VALID_DIFFICULTIES = {"easy", "medium", "hard"}
    PAGE_SIZE = 50

    try:
        queryset = Question.objects.all()

        search_term = request.query_params.get("q", "").strip()
        if search_term:
            queryset = queryset.filter(
                Q(question_text__icontains=search_term)
                | Q(answer_text__icontains=search_term)
                | Q(hint__icontains=search_term)
            )

        chapter_id = request.query_params.get("chapter_id")
        if chapter_id:
            queryset = queryset.filter(chapter_id=chapter_id)

        question_type = request.query_params.get("question_type")
        if question_type:
            if question_type not in VALID_QUESTION_TYPES:
                return Response(
                    {"status": "error", "message": f"Invalid question_type. Valid values: {sorted(VALID_QUESTION_TYPES)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(question_type=question_type)

        difficulty = request.query_params.get("difficulty")
        if difficulty:
            if difficulty not in VALID_DIFFICULTIES:
                return Response(
                    {"status": "error", "message": f"Invalid difficulty. Valid values: {sorted(VALID_DIFFICULTIES)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(difficulty=difficulty)

        marks_min = request.query_params.get("marks_min")
        if marks_min:
            queryset = queryset.filter(marks__gte=int(marks_min))

        marks_max = request.query_params.get("marks_max")
        if marks_max:
            queryset = queryset.filter(marks__lte=int(marks_max))

        queryset = queryset.prefetch_related(
            "options",
            "images",
            "answer_images",
            "answer_videos",
            "match_left_items",
            "match_right_items",
            Prefetch(
                "match_answers",
                queryset=MatchAnswer.objects.select_related("left_item", "right_item"),
            ),
            "grid_rows__cells",
        ).order_by("chapter_id", "question_number")

        # ── Pagination ─────────────────────────────────────────────────────
        total_count = queryset.count()
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except (ValueError, TypeError):
            page = 1
        offset = (page - 1) * PAGE_SIZE
        questions = list(queryset[offset: offset + PAGE_SIZE])

        serializer = QuestionSerializer(
            questions, many=True, context={"request": request}
        )

        return Response(
            {
                "status": "success",
                "data": serializer.data,
                "meta": {
                    "count": len(questions),
                    "total": total_count,
                    "page": page,
                    "page_size": PAGE_SIZE,
                    "has_next": (offset + PAGE_SIZE) < total_count,
                    "filters_applied": {
                        k: v for k, v in {
                            "q": search_term or None,
                            "chapter_id": chapter_id,
                            "question_type": question_type,
                            "difficulty": difficulty,
                            "marks_min": marks_min,
                            "marks_max": marks_max,
                        }.items() if v is not None
                    },
                },
            },
            status=status.HTTP_200_OK,
        )

    except ValueError as e:
        return Response(
            {"status": "error", "message": f"Invalid filter parameter: {e}"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except Exception as e:
        logger.error(f"Error in search_questions: {e}", exc_info=True)
        return Response(
            {"status": "error", "message": "An unexpected error occurred."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# Drawing Animation Views
from rest_framework import viewsets, filters
from django_filters.rest_framework import DjangoFilterBackend
from praccel.classroom.models import DrawingAnimation
from praccel.classroom.serializers import DrawingAnimationSerializer, DrawingAnimationListSerializer


class DrawingAnimationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    API endpoint for drawing animation variants.
    
    Supports filtering by:
    - shape: (Required) Shape key for filtering animations
    - is_active: Filter by active status
    
    Returns animations grouped by shape with variants.
    """
    queryset = DrawingAnimation.objects.all()
    serializer_class = DrawingAnimationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["shape_key", "is_active", "animation_type"]
    search_fields = ["shape_key", "variant_name"]
    ordering_fields = ["sequence_order", "created_at"]
    ordering = ["shape_key", "sequence_order"]
    
    def get_queryset(self):
        """Filter animations by shape_key if provided."""
        queryset = super().get_queryset()
        shape_key = self.request.query_params.get("shape", None)
        
        if shape_key:
            # Filter by shape_key and active status
            queryset = queryset.filter(
                shape_key=shape_key,
                is_active=True
            ).order_by("sequence_order")
        
        return queryset
    
    def list(self, request, *args, **kwargs):
        """
        Override list to provide grouped response by shape.
        
        GET /api/v2/drawing/animations/?shape=Circle
        """
        shape = request.query_params.get("shape", None)
        
        if not shape:
            # Return all active animations grouped by shape
            animations_by_shape = {}
            for shape_key in self.get_queryset().values_list("shape_key", flat=True).distinct():
                anims = self.get_queryset().filter(shape_key=shape_key)
                animations_by_shape[shape_key] = DrawingAnimationSerializer(anims, many=True).data
            
            return Response({
                "status": "success",
                "message": "All animations grouped by shape",
                "data": animations_by_shape,
            }, status=status.HTTP_200_OK)
        
        # Return specific shape animations
        animations = self.get_queryset().filter(shape_key=shape)
        
        if not animations.exists():
            return Response({
                "status": "error",
                "message": f"No animations found for shape: {shape}",
                "data": [],
            }, status=status.HTTP_200_OK)
        
        response_data = {
            "shape": shape,
            "animations": DrawingAnimationSerializer(animations, many=True).data,
            "total_variants": animations.count(),
        }
        
        return Response({
            "status": "success",
            "message": f"Animations for {shape}",
            "data": response_data,
        }, status=status.HTTP_200_OK)


# ============================================================================
# GAME ASSETS VIEWS
# ============================================================================


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_game_assets(request):
    """
    API endpoint to fetch all game vehicles and their variants.
    
    Optional query parameters:
    - mode: Filter by operation_mode (addition, subtraction, multiplication, division, mixed)
    
    Returns:
    - List of vehicles with their active variants
    - Each variant includes variant_name, image_url, thumbnail_url
    
    Example response:
    {
        "success": true,
        "message": "Game assets retrieved successfully",
        "data": [
            {
                "id": "uuid",
                "operation_mode": "addition",
                "display_name": "Car Race",
                "base_rotation": 0,
                "variants": [
                    {
                        "id": "uuid",
                        "variant_name": "Red Speedster",
                        "image_url": "https://cdn.praccel.com/car_red.webp",
                        "thumbnail_url": "https://cdn.praccel.com/car_red_thumb.webp",
                        "is_active": true
                    }
                ],
                "is_active": true
            }
        ]
    }
    """
    try:
        # Get optional mode filter
        mode = request.query_params.get("mode", None)
        
        # Start with active vehicles
        vehicles_qs = GameVehicle.objects.filter(is_active=True)
        
        # Filter by mode if provided
        if mode:
            vehicles_qs = vehicles_qs.filter(operation_mode=mode)
            
            if not vehicles_qs.exists():
                return Response({
                    "success": False,
                    "message": f"No active vehicles found for mode: {mode}",
                    "data": [],
                }, status=status.HTTP_200_OK)
        
        # Prefetch only active variants
        from django.db.models import Prefetch
        active_variants_prefetch = Prefetch(
            "variants",
            VehicleVariant.objects.filter(is_active=True).order_by("variant_name")
        )
        
        vehicles_qs = vehicles_qs.prefetch_related(active_variants_prefetch).order_by("operation_mode")
        
        # Serialize the data
        from praccel.classroom.serializers import GameVehicleSerializer
        serializer = GameVehicleSerializer(vehicles_qs, many=True)
        
        return Response({
            "success": True,
            "message": "Game assets retrieved successfully",
            "data": serializer.data,
        }, status=status.HTTP_200_OK)
        
    except Exception as e:
        logger.error(f"Error fetching game assets: {str(e)}")
        return Response({
            "success": False,
            "message": f"Error retrieving game assets: {str(e)}",
            "data": [],
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
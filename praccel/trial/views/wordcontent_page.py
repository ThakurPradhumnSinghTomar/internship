from praccel.trial.audio.utils import process_audio_loudness_and_normalize
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import generics
from rest_framework.pagination import PageNumberPagination

from django_filters.rest_framework import DjangoFilterBackend
from praccel.trial.audio.utils import calculate_loudness
from praccel.trial.serializer import WordContentAudioSerializer
from praccel.trial.myfilters import WordContentAudioFilter
from praccel.assignment.models import WordContentAudios


class LargePagination(PageNumberPagination):
    page_size = 200
    page_query_param = "page"
    page_size_query_param = "page_size"   # optional
    max_page_size = 2000


class WordContentAudioListView(generics.ListAPIView):
    queryset = WordContentAudios.objects.select_related(
        "word_content",
        "expert"
    )
    serializer_class = WordContentAudioSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_class = WordContentAudioFilter
    pagination_class = LargePagination


class ComputeLoudnessView(APIView):
    """
    Computes loudness for specific audio files.
    Accepts:
    {
        "audio_ids": [1, 2, 3]
    }
    """

    def post(self, request, *args, **kwargs):
        audio_ids = request.data.get("audio_ids")

        if not audio_ids or not isinstance(audio_ids, list):
            return Response(
                {"error": "audio_ids must be a list"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        final_results = []

        audios = WordContentAudios.objects.filter(
            id__in=audio_ids
        ).select_related("word_content", "expert")

        for audio in audios:
            try:
                loudness = calculate_loudness(audio.expert_audio)

                # Save loudness
                audio.loudness = loudness
                audio.save(update_fields=["loudness"])

                final_results.append({
                    "audio_id": audio.id,
                    "word": audio.word_content.word,
                    "expert": audio.expert.expert_name,
                    "loudness": loudness,
                    "status": "success",
                })

            except Exception as e:
                # DO NOT CRASH — return error per audio
                final_results.append({
                    "audio_id": audio.id,
                    "word": audio.word_content.word,
                    "expert": audio.expert.expert_name,
                    "error": str(e),
                    "status": "failed",
                })

        return Response(
            final_results,
            status=status.HTTP_200_OK,
        )


class NormalizeAndComputeLoudnessView(APIView):
    """
    Normalizes and recomputes loudness for specific audio files.
    Accepts:
    {
        "audio_ids": [1, 2, 3],
        "target_lufs": -16.0
    }
    """

    def post(self, request, *args, **kwargs):
        audio_ids = request.data.get("audio_ids")
        target_lufs = request.data.get("target_lufs", -16)

        if not audio_ids or not isinstance(audio_ids, list):
            return Response(
                {"error": "audio_ids must be a list"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        final_results = []

        audios = WordContentAudios.objects.filter(
            id__in=audio_ids
        ).select_related("word_content", "expert")

        for audio in audios:
            try:
                # Process loudness + normalize
                before, after = process_audio_loudness_and_normalize(
                    audio.expert_audio, target_lufs
                )

                # Save the new loudness
                audio.loudness = after
                audio.save(update_fields=["loudness"])

                final_results.append({
                    "audio_id": audio.id,
                    "word": audio.word_content.word,
                    "expert": audio.expert.expert_name,
                    "before_loudness": before,
                    "after_loudness": after,
                    "status": "success",
                })

            except Exception as e:
                # Do NOT crash — return clean per-audio failure
                final_results.append({
                    "audio_id": audio.id,
                    "word": audio.word_content.word,
                    "expert": audio.expert.expert_name,
                    "error": str(e),
                    "status": "failed",
                })

        return Response(final_results, status=status.HTTP_200_OK)


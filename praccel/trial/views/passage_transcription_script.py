import json
import pandas as pd
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.core.files.storage import default_storage
from rest_framework.parsers import MultiPartParser, FormParser

from praccel.assignment.models import ReadingContent, ReadingContentAudios
from praccel.assignment.utils import speech_to_text_for_script, standardize_wav_bytes


class GenerateTimedTranscriptFromExcelView(APIView):
    """
    API endpoint that accepts an Excel file containing 'title' column.
    It reads the titles, finds related reading content & expert audio,
    sends them to Azure STT, and updates `timed_transcript` JSONField.
    """

    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        excel_file = request.FILES.get("file")

        if not excel_file:
            return Response(
                {"error": "Please upload an Excel file with a 'title' column."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            df = pd.read_excel(excel_file)
        except Exception as e:
            return Response(
                {"error": f"Error reading Excel file: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Normalize columns
        df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

        if "title" not in df.columns:
            return Response(
                {"error": "Excel file must contain a column named 'title'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        processed, failed = [], []

        for _, row in df.iterrows():
            title = str(row["title"]).strip()
            if not title:
                continue

            try:
                reading_content = ReadingContent.objects.get(title__iexact=title)
            except ReadingContent.DoesNotExist:
                failed.append({"title": title, "error": "Reading content not found."})
                continue

            audios = ReadingContentAudios.objects.filter(reading_content=reading_content)
            if not audios.exists():
                failed.append({"title": title, "error": "No expert audio found."})
                continue

            for audio_obj in audios:
                try:

                    # Read and standardize audio bytes
                    with default_storage.open(audio_obj.expert_audio.name, "rb") as f:
                        audio_bytes = f.read()
                    audio_wav = standardize_wav_bytes(audio_bytes)

                    # Azure Speech-to-Text
                    azure_response = speech_to_text_for_script(
                        recording=audio_wav,
                        locale_language=reading_content.locale_language or "en-US",
                    )

                    # Parse and store simplified transcript
                    audio_obj.timed_transcript = azure_response
                    audio_obj.save(update_fields=["timed_transcript"])

                    processed.append({"title": title, "status": "success"})

                except Exception as e:
                    failed.append({"title": title, "error": str(e)})

        return Response(
            {
                "message": "Timed transcript generation completed.",
                "processed": processed,
                "failed": failed,
                "summary": {
                    "total": len(df),
                    "success": len([x for x in processed if x["status"] == "success"]),
                    "already_exists": len([x for x in processed if x["status"] == "already_exists"]),
                    "failed": len(failed),
                },
            },
            status=status.HTTP_200_OK,
        )



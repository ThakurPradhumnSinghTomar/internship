# views.py

import io
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
import pandas as pd
from django.http import HttpResponse
from rest_framework.views import APIView, Response
from rest_framework.permissions import IsAdminUser
from rest_framework.parsers import MultiPartParser


from praccel.assignment.models import ReadingContent, ReadingContentAudios
from praccel.utils.azure_parser import count_words_from_content, count_words_from_timed_transcript


@method_decorator(csrf_exempt, name="dispatch")
class ReadingContentWordMismatchAPIView(APIView):
    permission_classes = [IsAdminUser]
    parser_classes = [MultiPartParser]

    def post(self, request):
        excel_file = request.FILES.get("file")

        if not excel_file:
            return Response(
                {"error": "Excel file is required"},
                status=400,
            )

        df = pd.read_excel(excel_file)

        if "title" not in df.columns:
            return Response(
                {"error": "`title` column is required in Excel"},
                status=400,
            )

        results = []

        for _, row in df.iterrows():
            title = str(row["title"]).strip()

            try:
                rc = ReadingContent.objects.get(title=title)
            except ReadingContent.DoesNotExist:
                results.append({
                    "reading_content_words": None,
                    "timed_transcript_words": None,
                    "highlight_mismatch": "NOT_FOUND",
                })
                continue

            content_words = count_words_from_content(rc.content)

            audio = (
                ReadingContentAudios.objects
                .filter(reading_content=rc, default=True)
                .first()
            )
            if audio.timed_transcript:
                transcript_words = count_words_from_timed_transcript(audio.timed_transcript)
            else:
                results.append({
                    "title": title,
                    "reading_content_words": content_words,
                    "timed_transcript_words": "not available",
                    "highlight_mismatch": "unknown",
                    "note": "timed transcript is not availale"
                })
                continue

            mismatch = content_words != transcript_words

            rc.highlight_mismatch = mismatch
            rc.save(update_fields=["highlight_mismatch"])

            results.append({
                "title": title,
                "reading_content_words": content_words,
                "timed_transcript_words": transcript_words,
                "highlight_mismatch": mismatch,
            })

        # ---- Create Excel response ----
        output = io.BytesIO()
        result_df = pd.DataFrame(results)
        result_df.to_excel(output, index=False)
        output.seek(0)

        response = HttpResponse(
            output,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = "attachment; filename=word_mismatch_report.xlsx"
        return response

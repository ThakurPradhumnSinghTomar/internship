from django.db.models import Q
import pandas as pd
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser

from praccel.assignment.models import ReadingContent


class UpdatePassageExplanationView(APIView):
    """
    Upload an Excel file containing 'title', 'explanation',
    and optionally 'explanation_line_breaks' columns.
    """

    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        excel_file = request.FILES.get("file")

        if not excel_file:
            return Response(
                {"error": "Upload an Excel file containing 'title' and 'explanation' columns."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Read Excel
        try:
            df = pd.read_excel(excel_file)
        except Exception as e:
            return Response(
                {"error": f"Could not read Excel file: {str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Normalize columns
        df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

        if "title" not in df.columns or "explanation" not in df.columns:
            return Response(
                {"error": "Excel must contain 'title' and 'explanation' columns."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Clean inputs
        df = df.dropna(subset=["title"])
        df["title"] = df["title"].astype(str).str.strip()
        df["explanation"] = df["explanation"].astype(str).str.strip()

        # Explanation line breaks (optional)
        has_line_breaks = "explanation_line_breaks" in df.columns
        if has_line_breaks:
            df["explanation_line_breaks"] = df["explanation_line_breaks"].astype(str).str.strip()

        titles = df["title"].unique().tolist()

        # Case-insensitive matching
        query = Q()
        for t in titles:
            query |= Q(title__iexact=t)

        content_qs = ReadingContent.objects.filter(query)
        content_map = {rc.title.lower(): rc for rc in content_qs}

        updated, not_found, failed = [], [], []

        for _, row in df.iterrows():
            title = row["title"].strip()
            explanation_raw = row["explanation"]

            # Split into parts based on literal "\n"
            parts = explanation_raw.split("\\n")

            # Calculate word-count breakpoints
            word_counts = []
            count = 0
            for part in parts[:-1]:
                words = part.strip().split()
                count += len(words)
                word_counts.append(count - 1)

            # Clean explanation
            cleaned_explanation = " ".join(part.strip() for part in parts)

            # Convert list to string
            explanation_line_breaks = ",".join(map(str, word_counts)) if word_counts else None

            rc = content_map.get(title.lower())

            if not rc:
                not_found.append({"title": title})
                continue

            try:
                changed = False

                # Update explanation
                if rc.explanation != cleaned_explanation:
                    rc.explanation = cleaned_explanation
                    changed = True

                if rc.explanation_line_breaks != explanation_line_breaks:
                    rc.explanation_line_breaks = explanation_line_breaks
                    changed = True

                if changed:
                    rc.save(update_fields=["explanation", "explanation_line_breaks"])

                updated.append({"title": title})

            except Exception as e:
                failed.append({"title": title, "error": str(e)})

        return Response(
            {
                "message": "Passage explanation update completed.",
                "updated": updated,
                "not_found": not_found,
                "failed": failed,
                "summary": {
                    "total_rows": len(df),
                    "updated": len(updated),
                    "not_found": len(not_found),
                    "failed": len(failed),
                },
            },
            status=status.HTTP_200_OK,
        )


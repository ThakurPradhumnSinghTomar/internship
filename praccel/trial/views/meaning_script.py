import zipfile
import tempfile
from pathlib import Path

import pandas as pd
from django.core.files import File
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.assignment.models import (
    PART_OF_SPEECH_CHOICES,
    Meaning,
    ReadingContent,
    ReadingContentMeaningMapping,
)


class CsvImportView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        csv_file = request.FILES.get("csv_file")
        media_zip = request.FILES.get("media_zip")

        if not csv_file:
            return Response(
                {"status": "error", "error": "csv_file is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        temp_dir = None

        try:
            # ---------- READ CSV / EXCEL ----------
            name = csv_file.name.lower()
            if name.endswith(".csv"):
                df = pd.read_csv(csv_file, na_filter=False)
            elif name.endswith((".xls", ".xlsx")):
                df = pd.read_excel(csv_file, na_filter=False)
            else:
                return Response(
                    {"status": "error", "error": "File must be CSV or Excel"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # ---------- REQUIRED COLUMNS ----------
            required_columns = [
                "word phrase",
                "parts of speech",
                "generic meaning",
                "passage meaning",
                "reading content title",
                "index",
            ]

            missing = set(required_columns) - set(df.columns)
            if missing:
                return Response(

                    {
                        "status": "error",
                        "error": f"Missing columns: {', '.join(missing)}",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # ---------- OPTIONAL MEDIA ZIP ----------
            media_files = {}
            if media_zip:
                temp_dir = tempfile.TemporaryDirectory()
                with zipfile.ZipFile(media_zip) as z:
                    z.extractall(temp_dir.name)

                for path in Path(temp_dir.name).rglob("*"):
                    if path.is_file():
                        media_files[path.name.lower()] = path

            # ---------- COUNTERS ----------
            results_log = []
            meanings_created = meanings_updated = 0
            mappings_created = mappings_updated = 0
            valid_pos = {c[0] for c in PART_OF_SPEECH_CHOICES}

            # ---------- PROCESS ROWS ----------
            for idx, row in df.iterrows():
                row_num = idx + 2

                try:
                    word = str(row["word phrase"]).strip()
                    pos = str(row["parts of speech"]).strip().lower()
                    generic = str(row["generic meaning"]).strip()
                    passage = str(row["passage meaning"]).strip()
                    title = str(row["reading content title"]).strip()
                    index = int(row["index"])

                    # Optional column
                    media_name = str(row.get("media_file", "")).strip().lower()

                    if not word or not pos or not title:
                        results_log.append(f"Row {row_num}: missing required fields")
                        continue

                    if pos not in valid_pos:
                        results_log.append(
                            f"Row {row_num}: invalid POS '{pos}'"
                        )
                        continue

                    reading_content = ReadingContent.objects.filter(
                        title=title
                    ).first()
                    if not reading_content:
                        results_log.append(
                            f"Row {row_num}: ReadingContent '{title}' not found"
                        )
                        continue

                    meaning, created = Meaning.objects.get_or_create(
                        word_phrase=word,
                        type=pos,
                        defaults={"generic_meaning": generic},
                    )

                    if created:
                        meanings_created += 1
                    elif generic and meaning.generic_meaning != generic:
                        meaning.generic_meaning = generic
                        meaning.save()
                        meanings_updated += 1

                    if media_name and media_name not in media_files:
                        results_log.append(
                            f"Row {row_num}: media file '{media_name}' not found in ZIP"
                        )

                    # ---------- OPTIONAL MEDIA ATTACH ----------
                    if (
                        media_name
                        and media_name in media_files
                        and not meaning.media
                    ):
                        with open(media_files[media_name], "rb") as f:
                            meaning.media.save(media_name, File(f), save=True)

                    mapping, created_map = (
                        ReadingContentMeaningMapping.objects.get_or_create(
                            reading_content=reading_content,
                            meaning=meaning,
                            defaults={
                                "passage_meaning": passage,
                                "index": index,
                            },
                        )
                    )

                    if created_map:
                        mappings_created += 1
                    else:
                        changed = False
                        if passage and mapping.passage_meaning != passage:
                            mapping.passage_meaning = passage
                            changed = True
                        if mapping.index != index:
                            mapping.index = index
                            changed = True

                        if changed:
                            mapping.save()
                            mappings_updated += 1

                except Exception as e:
                    results_log.append(f"Row {row_num}: {str(e)}")

            return Response(
                {
                    "processed": len(df),
                    "meanings_created": meanings_created,
                    "meanings_updated": meanings_updated,
                    "mappings_created": mappings_created,
                    "mappings_updated": mappings_updated,
                    "results": results_log,
                },
                status=status.HTTP_200_OK,
            )

        finally:
            if temp_dir:
                temp_dir.cleanup()


import io
import logging
import os
import random
import string
import subprocess
import tempfile
from io import BytesIO
from urllib.parse import urlparse
from zipfile import ZipFile

import boto3
import pandas as pd
from botocore.exceptions import ClientError
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.assignment.models import (
    Expert,
    ReadingContent,
    ReadingContentAudios,
    ReadingContentImages,
    ReadingContentWCPMMapping,
    ReadingContentWordsMapping,
    WordContent,
    WordContentAudios,
)
from praccel.school.models import (
    School,
    SchoolBranch,
    Section,
    Standard,
    Textbook,
    TextbookChapter,
)
from praccel.users.models import Student, User

COMMON_NAMES = {
    "mohammad",
    "ahmed",
    "muhammad",
    "mohammed",
    "mohamad",
    "mhd",
    "md",
    "hawwa",
    "mahammed",
    "Mahammad",
    "muhammed",
    "mahamad",
    "mohamed",
    "mohd",
    "muhd",
    "ahmd",
}

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def get_trail_story(request):
    try:
        standard = Standard.objects.get(name=request.GET.get("standard"))
        # standard = Standard.objects.get(name='1')
        # print(standard)
        stories = (
            ReadingContent.objects.filter(
                type="passage", standard__name=standard.name, trial=True, active=True
            )
            .prefetch_related(
                "content_images", "expert_audios", "meaning_mappings__meaning"
            )
            .order_by("?")
        )

        # Check if stories exist
        if not stories.exists():
            return Response(
                {"message": "No stories found for the specified standard."},
                status=status.HTTP_404_NOT_FOUND,
            )

        story_list = []
        for story in stories:
            expert_audio_data = [
                {
                    "id": audio.id,
                    "expert_audio": audio.expert_audio.url
                    if audio.expert_audio
                    else None,
                }
                for audio in story.expert_audios.all()
            ]

            images = story.content_images.all()
            images_data = [
                {
                    "word_index": img.word_index,
                    "high_resolution": img.high_resolution.url
                    if img.high_resolution
                    else None,
                    "medium_resolution": img.medium_resolution.url
                    if img.medium_resolution
                    else None,
                    "low_resolution": img.low_resolution.url
                    if img.low_resolution
                    else None,
                }
                for img in images
            ]
            words_data = [
                {
                    "word": word.word,
                    "part_of_speech": word.part_of_speech,
                    # 'expert_audio': word.expert_audio,
                    # 'expert_name': word.expert_name
                }
                for word in story.words.all()
            ]
            meaning_words = [
                {
                    "id": mapping.id,
                    "word_phrase": mapping.meaning.word_phrase,
                    "generic_meaning": mapping.meaning.generic_meaning,
                    "type": mapping.meaning.type,
                    "root_word": mapping.meaning.root_word,
                    "media": mapping.meaning.media.url
                    if mapping.meaning.media
                    else None,
                    "example": mapping.meaning.example,
                    "passage_meaning": mapping.passage_meaning,
                }
                for mapping in story.meaning_mappings.all()
            ]

            story_list.append(
                {
                    "id": story.id,
                    "title": story.title,
                    "content": story.content,
                    "words": words_data,
                    "expert_audio": expert_audio_data,
                    "images": images_data,
                    "meaning": meaning_words,
                }
            )

        return Response(data=story_list, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class WordContentBulkUploadView(APIView):
    parser_classes = (MultiPartParser, FormParser)

    def _process_excel_data(self, excel_file):
        """
        Process the Excel file and return a DataFrame.
        Ensures required columns including 'audio_filename' are present.
        """
        try:
            df = pd.read_excel(excel_file)
            # Sanitize column names
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

            # 'audio_filename' is now a required column
            required_columns = {"words", "part_of_speech", "audio_filename"}
            if not required_columns.issubset(df.columns):
                missing = required_columns - set(df.columns)
                raise ValueError(f"Missing required columns in Excel file: {missing}")

            # Fill any NaN values to avoid errors
            df.fillna({"pronunciation": "", "audio_filename": ""}, inplace=True)
            return df
        except Exception as e:
            raise ValueError(f"Error processing Excel file: {e}")

    def _extract_audio_files(self, zip_file):
        """
        Extract audio files from zip and return a dictionary mapping
        the lowercase base filename (no extension) to its content and original name.
        This allows for a fast O(1) lookup.
        """
        audio_files_map = {}
        try:
            with ZipFile(zip_file, "r") as zip_ref:
                for file_path in zip_ref.namelist():
                    # Ignore metadata folders and non-audio files
                    if file_path.startswith(
                        "__MACOSX"
                    ) or not file_path.lower().endswith((".mp3", ".wav")):
                        continue

                    # Use os.path.basename to handle files inside folders in the zip
                    original_filename = os.path.basename(file_path)
                    base_name, _ = os.path.splitext(original_filename)

                    audio_files_map[base_name.lower()] = {
                        "original_name": original_filename,
                        "content": zip_ref.read(file_path),
                    }
        except Exception as e:
            raise ValueError(
                f"Error extracting ZIP file. It may be corrupted or in an invalid format. Details: {e}"
            )

        return audio_files_map

    def post(self, request, *args, **kwargs):
        excel_file = request.FILES.get("excel_file")
        audio_zip = request.FILES.get("audio_files")

        if not excel_file or not audio_zip:
            return Response(
                {"error": "Both an Excel file and a ZIP file with audio are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            df = self._process_excel_data(excel_file)
            # Create a lookup map of all audio files from the ZIP for fast access
            audio_files_map = self._extract_audio_files(audio_zip)

            results = []
            expert = Expert.objects.get(expert_name="Sunitha")

            with transaction.atomic():
                for _, row in df.iterrows():
                    word = str(row["words"]).strip()
                    pos = str(row["part_of_speech"]).strip()
                    pronunciation = str(row.get("pronunciation", "")).strip()
                    audio_filename_from_sheet = str(row["audio_filename"]).strip()

                    if not audio_filename_from_sheet:
                        results.append(
                            {
                                "word": word,
                                "part_of_speech": pos,
                                "status": "failed",
                                "error": "Audio filename is missing in the Excel row.",
                            }
                        )
                        continue

                    # Prepare the key for lookup: lowercase base filename without extension
                    lookup_key = os.path.splitext(audio_filename_from_sheet)[0].lower()

                    # Direct O(1) lookup in the map. No more searching!
                    audio_data = audio_files_map.get(lookup_key)

                    if not audio_data:
                        results.append(
                            {
                                "word": word,
                                "part_of_speech": pos,
                                "status": "failed",
                                "error": f'Audio file "{audio_filename_from_sheet}" specified in Excel not found in the ZIP archive.',
                            }
                        )
                        continue

                    word_content, wc_created = WordContent.objects.get_or_create(
                        word=word.lower(),
                        part_of_speech=pos.lower(),
                        defaults={"pronunciation": pronunciation},
                    )

                    if not wc_created and word_content.pronunciation != pronunciation:
                        word_content.pronunciation = pronunciation
                        word_content.save(update_fields=["pronunciation"])

                    WordContentAudios.objects.filter(word_content=word_content).update(
                        default=False
                    )

                    # Save the audio file content to storage
                    audio_path = (
                        f'word_content/expert_audio/{audio_data["original_name"]}'
                    )
                    saved_path = default_storage.save(
                        audio_path, ContentFile(audio_data["content"])
                    )

                    (
                        audio_entry,
                        wca_created,
                    ) = WordContentAudios.objects.update_or_create(
                        word_content=word_content,
                        expert=expert,
                        defaults={"expert_audio": saved_path, "default": True},
                    )

                    results.append(
                        {
                            "word": word,
                            "part_of_speech": pos,
                            "status": "created" if wca_created else "updated",
                            "audio_path": audio_entry.expert_audio.url,
                        }
                    )

            failed_count = sum(1 for r in results if r["status"] == "failed")
            return Response(
                {
                    "message": "Processing completed.",
                    "summary": {
                        "total_rows": len(df),
                        "processed": len(results) - failed_count,
                        "failed": failed_count,
                        "created": sum(1 for r in results if r["status"] == "created"),
                        "updated": sum(1 for r in results if r["status"] == "updated"),
                    },
                    "results": results,
                },
                status=status.HTTP_200_OK,
            )

        except (ValueError, Expert.DoesNotExist) as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            # logger.error(f"Error in bulk upload: {e}", exc_info=True)
            return Response(
                {"error": f"An unexpected error occurred: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class TextbookBulkUploadView(APIView):
    parser_classes = (MultiPartParser, FormParser)

    def process_excel_data(self, excel_file):
        """Process Excel file and return DataFrame"""
        try:
            df = pd.read_excel(excel_file, engine="openpyxl")
            # Clean column names - remove spaces and convert to lowercase
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

            # Validate required columns - updated with new column names
            required_columns = {
                "title",
                "chapter_name",
                "content_type",
                "textbook_type",
                "textbook",
                "expert",  # New required field
                "content_with_linebreaks",
                "content_without_linebreaks",
                "standard",
                "sequence_number",
                "number_of_words",  # Changed from no_of_words
                "time(s)",
                "azure_output_(english_us)",
                "azure_output_(english_india)",
                "file",
            }

            if not required_columns.issubset(df.columns):
                missing = required_columns - set(df.columns)
                raise ValueError(f"Missing required columns: {missing}")

            return df
        except Exception as e:
            raise ValueError(f"Error processing Excel file: {str(e)}")

    def extract_audio_files(self, zip_file):
        """Extract audio files from zip and return dictionary of filenames"""
        audio_files = {}
        try:
            with ZipFile(zip_file) as zip_ref:
                all_files = zip_ref.namelist()
                # logger.info(f"Files in ZIP: {all_files}")

                for filename in all_files:
                    if filename.lower().endswith((".mp3", ".wav")):
                        clean_filename = os.path.basename(filename)
                        audio_files[clean_filename.lower()] = {
                            "original_name": filename,
                            "content": zip_ref.read(filename),
                        }

                # logger.info(f"Found {len(audio_files)} audio files")

        except Exception as e:
            logger.error(f"Error extracting ZIP file: {str(e)}")
            raise

        return audio_files

    def post(self, request, *args, **kwargs):
        """
        Bulk upload reading content from Excel and audio files from zip.
        """
        try:
            excel_file = request.FILES.get("excel_file")
            audio_zip = request.FILES.get("audio_files")
            is_default = request.data.get("is_default", "").lower() == "true"

            if not excel_file or not audio_zip:
                return Response(
                    {"error": "Both excel_file and audio_files are required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            df = self.process_excel_data(excel_file)
            # logger.info(f"Excel data loaded: {len(df)} rows")

            audio_files = self.extract_audio_files(audio_zip)
            # logger.info(f"Available audio files: {list(audio_files.keys())}")

            with transaction.atomic():
                results = []

                for _, row in df.iterrows():
                    try:
                        chapter_name = row["chapter_name"].strip()
                        textbook_name = row["textbook"].strip()
                        locale_lan = row["suitable_for_india_english"]

                        standard = Standard.objects.get(name=row["standard"])

                        # Ensure textbook exists
                        textbook = Textbook.objects.get(
                            name=textbook_name, standard=standard
                        )

                        # Get the page number directly.
                        page_number = row["page_number"]

                        # Convert the 'textbook_listening' column (e.g., "Yes", "No", "TRUE") to a boolean.
                        is_textbook_listening = str(
                            row["textbook_listening"]
                        ).strip().lower() in ["yes", "true", "1"]

                        # Ensure textbook chapter is assigned to a textbook
                        textbook_chapter = TextbookChapter.objects.get(
                            title=chapter_name,
                            textbook=textbook,
                            type__iexact=row["textbook_type"].strip().lower(),
                            # sequence_number= row["sequence_number"]
                        )

                        expert_name = row["expert"].strip()
                        expert = Expert.objects.get(expert_name=expert_name)

                        sub_chapter_name = row["sub_chapter_name"]
                        sub_chapter_number = row["sub_chapter_number"]

                        # Create or update ReadingContent
                        (
                            reading_content,
                            created,
                        ) = ReadingContent.objects.update_or_create(
                            title=row["title"],
                            defaults={
                                "active": True,
                                "trial": False,
                                "locale_language": "en-IN"
                                if str(locale_lan).strip().lower() == "yes"
                                else "en-US",
                                "content": row["content_without_linebreaks"],
                                "algorithm": "v15",
                                "algorithm_details": None,
                                "line_breaks": None,
                                "standard": standard,
                                "sequence_number": row["sequence_number"],
                                "textbook_chapter": textbook_chapter,
                                "type": "textbook",
                                "page_number": page_number,
                                "textbook_listening": is_textbook_listening,
                                "sub_chapter_name": sub_chapter_name,
                                "sub_chapter_number": sub_chapter_number,
                            },
                        )

                        # Handle audio file
                        audio_filename = row["file"].strip().lower()
                        if audio_filename in audio_files:
                            audio_data = audio_files[audio_filename]

                            # Save audio file
                            audio_path = f'reading_content/expert_audio/{audio_data["original_name"]}'
                            saved_path = default_storage.save(
                                audio_path, ContentFile(audio_data["content"])
                            )

                            # is_ai_expert = expert_name.lower() == 'ai'

                            # if is_ai_expert:
                            #     ReadingContentAudios.objects.filter(
                            #         reading_content=reading_content
                            #     ).update(default=False)
                            if len(saved_path) > 100:
                                logger.warning(f"File path too long: {saved_path}")
                            if len(expert_name) > 100:
                                logger.warning(f"Expert name too long: {expert_name}")

                            audio_defaults = {
                                "expert_audio": saved_path,
                                "default": False,
                            }
                            (
                                audio_entry,
                                audio_created,
                            ) = ReadingContentAudios.objects.update_or_create(
                                reading_content=reading_content,
                                expert=expert,
                                defaults=audio_defaults,
                            )

                            if is_default:
                                ReadingContentAudios.objects.filter(
                                    reading_content=reading_content
                                ).exclude(id=audio_entry.id).update(default=False)

                                audio_entry.default = True
                                audio_entry.save()

                        results.append(
                            {
                                "title": row["title"],
                                "status": "created" if created else "updated",
                                "audio_status": "added"
                                if audio_filename in audio_files
                                else "missing",
                            }
                        )

                    except Exception as e:
                        logger.error(f"Error processing row {row['title']}: {str(e)}")
                        results.append(
                            {
                                "title": row["title"],
                                "status": "failed",
                                "audio_status": "error",
                                "error": str(e),
                            }
                        )

                return Response(
                    {
                        "message": "Processing completed successfully",
                        "total_processed": len(results),
                        "failed": len([r for r in results if r["status"] == "failed"]),
                        "created_or_updated": len(
                            [
                                r
                                for r in results
                                if r["status"] in ["created", "updated"]
                            ]
                        ),
                        "audio_files_processed": len(
                            [r for r in results if r["audio_status"] == "added"]
                        ),
                        "results": results,
                    },
                    status=status.HTTP_200_OK,
                )

        except Exception as e:
            logger.error(f"Error in bulk upload: {str(e)}", exc_info=True)
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class PassageContentUploadView(APIView):
    parser_classes = (MultiPartParser, FormParser)

    def clean_text_field(self, value, max_length=100):
        """Clean text fields and ensure they don't exceed max_length"""
        if pd.isna(value):
            return ""
        # Convert to lowercase and normalize whitespace
        cleaned = str(value).strip().lower()
        # Remove any hidden characters
        cleaned = "".join(char for char in cleaned if char.isprintable())
        if len(cleaned) > max_length:
            logger.warning(f"Text exceeding {max_length} chars: {cleaned}")
        return cleaned

    def process_excel_data(self, excel_file):
        """Process Excel file and return DataFrame with standardized columns"""
        try:
            df = pd.read_excel(excel_file)

            # Debug: Print original columns
            logger.debug(f"Original columns: {df.columns.tolist()}")
            logger.debug(f"Sample row: {df.iloc[0].to_dict()}")

            # print(f"Columns before renaming: {df.columns.tolist()}")
            df.columns = [str(col) for col in df.columns]
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
            # print(f"Columns after renaming: {df.columns.tolist()}")

            # Map Excel columns to expected names
            column_mapping = {
                "title": "title",
                "audio_file_name": "audio_file_name",
                "content_type": "content_type",
                "content": "content",
                "sequence_number": "sequence_number",
                "standard": "standard",
                "wcpm": "wcpm",
                "audio_content_with_commas": "audio_content_with_commas",
                "azure_output(us_english)": "azure_output_us_english",
                "azure_output_(india_english)": "azure_output_india_english",
                "suitable_for_india_english": "suitable_for_india_english",
                "algorithm_test_with_azure_words": "algorithm_test_with_azure_words",
            }

            # Rename columns if they exist
            for old_col, new_col in column_mapping.items():
                if old_col in df.columns:
                    df = df.rename(columns={old_col: new_col})

            # Clean text fields
            text_columns = [
                "title",
                "content_type",
                "standard",
                "audio_content_with_commas",
                "azure_output_us_english",
                "azure_output_india_english",
                "algorithm_test_with_azure_words",
            ]

            for col in text_columns:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: self.clean_text_field(x))

            # Debug: Print processed columns
            logger.debug(f"Processed columns: {df.columns.tolist()}")
            logger.debug(f"Processed sample row: {df.iloc[0].to_dict()}")

            return df

        except Exception as e:
            logger.error(f"Error processing Excel file: {str(e)}", exc_info=True)
            raise ValueError(f"Error processing Excel file: {str(e)}")

    def extract_audio_files(self, zip_file):
        """Extract audio files from zip and return dictionary of filenames"""
        audio_files = {}
        try:
            with ZipFile(zip_file) as zip_ref:
                all_files = zip_ref.namelist()
                # logger.info(f"Files in ZIP: {all_files}")

                for filename in all_files:
                    if filename.lower().endswith((".mp3", ".wav")):
                        clean_filename = os.path.basename(filename)
                        audio_files[clean_filename.lower()] = {
                            "original_name": filename,
                            "content": zip_ref.read(filename),
                        }

                # logger.info(f"Found {len(audio_files)} audio files")

        except Exception as e:
            logger.error(f"Error extracting ZIP file: {str(e)}")
            raise

        return audio_files

    def post(self, request, *args, **kwargs):
        """Handle bulk upload of textbook content with audio files from ZIP."""
        try:
            excel_file = request.FILES.get("excel_file")
            audio_zip = request.FILES.get("audio_files")
            is_default = request.data.get("is_default", "").lower() == "true"

            if not excel_file or not audio_zip:
                return Response(
                    {"error": "Both excel_file and audio_files (ZIP) are required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Process Excel data
            df = self.process_excel_data(excel_file)
            # logger.info(f"Excel data loaded: {len(df)} rows")
            required_columns = [
                "title",
                "standard",
                "audio_file_name",
                "content",
                "sequence_number",
            ]
            missing_columns = [col for col in required_columns if col not in df.columns]

            if missing_columns:
                return Response(
                    {
                        "error": f'Missing required columns in Excel file: {", ".join(missing_columns)}'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Extract audio files from ZIP
            audio_files = self.extract_audio_files(audio_zip)
            # logger.info(f"Available audio files: {list(audio_files.keys())}")
            # expert_name = row['title_name'].split('_')[-1]
            # Get AI expert
            ai_expert = Expert.objects.get(expert_name="AI")

            with transaction.atomic():
                results = []

                for _, row in df.iterrows():
                    try:
                        # Debug log the data being processed
                        logger.debug(f"Processing row data: {row.to_dict()}")
                        locale_lan = row["suitable_for_india_english"]
                        # Get or create standard
                        standard = Standard.objects.get(name=row["standard"])
                        wcpm = int(row["title"].split("_")[2])
                        wcpm_mapping = ReadingContentWCPMMapping.objects.filter(
                            min_wcpm__lte=wcpm, max_wcpm__gte=wcpm
                        ).first()

                        if not wcpm_mapping:
                            # logger.info(f"No WCPM mapping found for value: {wcpm}")
                            raise ValueError(f"No WCPM mapping found for value: {wcpm}")
                        (
                            reading_content,
                            created,
                        ) = ReadingContent.objects.update_or_create(
                            title=self.clean_text_field(row["title"]),
                            defaults={
                                "active": True,
                                "trial": False,
                                "locale_language": "en-IN"
                                if str(locale_lan).strip().lower() == "yes"
                                else "en-US",
                                "content": row["content"],
                                "algorithm": "v15",
                                "algorithm_details": None,
                                "line_breaks": None,
                                "wcpm_map": wcpm_mapping,
                                "standard": standard,
                                "sequence_number": row["sequence_number"],
                                "type": "passage",
                            },
                        )
                        # Handle audio file
                        audio_filename = str(row["audio_file_name"]).strip().lower()
                        if audio_filename in audio_files:
                            audio_data = audio_files[audio_filename]

                            # Save audio file
                            audio_path = f'reading_content/expert_audio/{audio_data["original_name"]}'
                            saved_path = default_storage.save(
                                audio_path, ContentFile(audio_data["content"])
                            )

                            # ReadingContentAudios.objects.filter(
                            #     reading_content=reading_content
                            # ).update(default=False)

                            (
                                audio_entry,
                                audio_created,
                            ) = ReadingContentAudios.objects.update_or_create(
                                reading_content=reading_content,
                                expert=ai_expert,
                                defaults={"expert_audio": saved_path, "default": False},
                            )
                            if is_default:
                                ReadingContentAudios.objects.filter(
                                    reading_content=reading_content
                                ).exclude(id=audio_entry.id).update(default=False)

                                audio_entry.default = True
                                audio_entry.save()

                        results.append(
                            {
                                "title": row["title"],
                                "status": "created" if created else "updated",
                                "audio_status": "added"
                                if audio_filename in audio_files
                                else "missing",
                            }
                        )

                    except Exception as e:
                        logger.error(f"Error processing row: {str(e)}", exc_info=True)
                        results.append(
                            {
                                "title": row["title"],
                                "status": "failed",
                                "audio_status": "error",
                                "error": str(e),
                            }
                        )

                return Response(
                    {
                        "message": "Processing completed successfully",
                        "total_processed": len(results),
                        "failed": len([r for r in results if r["status"] == "failed"]),
                        "created_or_updated": len(
                            [
                                r
                                for r in results
                                if r["status"] in ["created", "updated"]
                            ]
                        ),
                        "audio_files_processed": len(
                            [r for r in results if r["audio_status"] == "added"]
                        ),
                        "results": results,
                    },
                    status=status.HTTP_200_OK,
                )

        except Exception as e:
            logger.error(f"Error in bulk upload: {str(e)}", exc_info=True)
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class BulkDeleteReadingContentView(APIView):
    parser_classes = (MultiPartParser, FormParser)
    permission_classes = [AllowAny]

    def process_excel_data(self, excel_file):
        """Process Excel file and extract reading content titles"""
        try:
            df = pd.read_excel(excel_file)
            # Clean column names - remove spaces and convert to lowercase
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
            logger.debug(f"Original columns: {df.columns.tolist()}")

            # Check if title column exists
            if "title_name" not in df.columns and "title" not in df.columns:
                raise ValueError(
                    "Excel file must contain a 'title_name' or 'title' column"
                )

            # Get the title column
            title_column = "title_name" if "title_name" in df.columns else "title"

            # Extract titles, clean them and remove duplicates
            titles = (
                df[title_column]
                .apply(lambda x: str(x).strip() if not pd.isna(x) else "")
                .tolist()
            )
            titles = [title for title in titles if title]  # Remove empty strings

            logger.info(f"Found {len(titles)} titles to process")
            return titles

        except Exception as e:
            logger.error(f"Error processing Excel file: {str(e)}", exc_info=True)
            raise ValueError(f"Error processing Excel file: {str(e)}")

    def post(self, request, *args, **kwargs):
        """Handle deletion of reading content based on titles from Excel."""
        try:
            excel_file = request.FILES.get("excel_file")

            if not excel_file:
                return Response(
                    {"error": "Excel file is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Process Excel data to get titles
            titles = self.process_excel_data(excel_file)

            if not titles:
                return Response(
                    {
                        "message": "No valid titles found in the Excel file",
                        "titles_processed": 0,
                        "content_deleted": 0,
                    },
                    status=status.HTTP_200_OK,
                )

            deleted_count = 0
            not_found = []
            deletion_details = []

            with transaction.atomic():
                for title in titles:
                    try:
                        # Find reading content by title
                        reading_content = ReadingContent.objects.filter(
                            title__iexact=title
                        ).first()

                        if not reading_content:
                            not_found.append(title)
                            continue

                        # Get the reading content ID before deletion for logging
                        content_id = reading_content.id
                        content_title = reading_content.title

                        # First delete all word mappings associated with this reading content
                        # Assume there's a model like ReadingContentWordMapping with a ForeignKey to ReadingContent
                        # Adjust the model name as per your actual implementation
                        # from praccel.assignment.models import ReadingContentWordsMapping

                        word_mapping_count = ReadingContentWordsMapping.objects.filter(
                            reading_content=reading_content
                        ).count()

                        ReadingContentWordsMapping.objects.filter(
                            reading_content=reading_content
                        ).delete()

                        # Now delete the reading content itself
                        reading_content.delete()

                        deleted_count += 1
                        deletion_details.append(
                            {
                                "title": content_title,
                                "id": content_id,
                                "word_mappings_deleted": word_mapping_count,
                                "status": "deleted",
                            }
                        )

                        logger.info(
                            f"Deleted reading content: {content_title} (ID: {content_id}) with {word_mapping_count} word mappings"
                        )

                    except Exception as e:
                        logger.error(
                            f"Error deleting reading content '{title}': {str(e)}",
                            exc_info=True,
                        )
                        deletion_details.append(
                            {"title": title, "status": "error", "error": str(e)}
                        )

            return Response(
                {
                    "message": "Deletion process completed",
                    "titles_processed": len(titles),
                    "content_deleted": deleted_count,
                    "content_not_found": not_found,
                    "deletion_details": deletion_details,
                },
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            logger.error(f"Error in bulk deletion: {str(e)}", exc_info=True)
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AudioAnalysisView(APIView):
    """API to analyze audio file loudness (LUFS) and generate an Excel report with word and reading content sheets."""

    permission_classes = [AllowAny]  # Adjust permissions as needed

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Configure for S3 storage based on environment variables
        self.use_s3 = bool(os.environ.get("DJANGO_AWS_STORAGE_BUCKET_NAME"))

        if self.use_s3:
            self.s3_bucket = os.environ.get("DJANGO_AWS_STORAGE_BUCKET_NAME")
            self.s3_region = os.environ.get("DJANGO_AWS_S3_REGION_NAME")
            self.s3_media_prefix = "media/"  # Based on your S3 URL structure

            # Initialize S3 client with proper credentials
            self.s3_client = boto3.client(
                "s3",
                aws_access_key_id=os.environ.get("DJANGO_AWS_ACCESS_KEY_ID"),
                aws_secret_access_key=os.environ.get("DJANGO_AWS_SECRET_ACCESS_KEY"),
                region_name=self.s3_region,
            )
            logger.info(
                f"Using S3 storage with bucket: {self.s3_bucket}, region: {self.s3_region}"
            )

    def extract_s3_key(self, file_path):
        """Extract the S3 key from various file path formats"""

        # If it's a full S3 URL (https://praccel.s3.amazonaws.com/media/word_content/...)
        if file_path.startswith("http"):
            # Extract the path part after the bucket name
            parsed_url = urlparse(file_path)
            path = parsed_url.path

            # Remove leading slash if present
            if path.startswith("/"):
                path = path[1:]

            return path

        # If it's a Django storage path relative to media (word_content/expert_audio/file.mp3)
        elif not file_path.startswith(self.s3_media_prefix):
            return f"{self.s3_media_prefix}{file_path}"

        # If it already includes the media prefix
        return file_path

    def get_file_path(self, audio_file, temp_dir):
        """Get file path for processing, downloading from S3 if necessary"""

        if self.use_s3:
            # Get string representation of the file path
            file_path = str(audio_file)

            # Extract S3 key
            s3_key = self.extract_s3_key(file_path)
            logger.debug(f"Extracted S3 key: {s3_key}")

            # Create temp file path
            temp_file_path = os.path.join(temp_dir, os.path.basename(s3_key))

            try:
                # Download file from S3
                print(f"Downloading from S3 bucket {self.s3_bucket}, key: {s3_key}")
                self.s3_client.download_file(self.s3_bucket, s3_key, temp_file_path)
                return temp_file_path, s3_key
            except ClientError as e:
                print(f"Error downloading file from S3: {str(e)}")
                raise
        else:
            # Using local file storage
            return audio_file.path, str(audio_file.path)

    def get_file_size(self, file_path_or_key):
        """Get file size in MB"""
        if self.use_s3:
            try:
                response = self.s3_client.head_object(
                    Bucket=self.s3_bucket, Key=file_path_or_key
                )
                return response["ContentLength"] / (1024 * 1024)
            except ClientError as e:
                logger.error(f"Error getting S3 object size: {str(e)}")
                return None
        else:
            return os.path.getsize(file_path_or_key) / (1024 * 1024)

    def get_lufs(self, file_path):
        """Returns LUFS loudness level of an audio file using FFmpeg"""
        command = [
            "ffmpeg",
            "-i",
            file_path,
            "-filter_complex",
            "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ]
        result = subprocess.run(command, capture_output=True, text=True)

        # Extract LUFS value from FFmpeg output
        for line in result.stderr.split("\n"):
            if "input_i" in line:
                try:
                    lufs_value = float(
                        line.split(":")[-1].replace('"', "").replace(",", "").strip()
                    )
                    return lufs_value
                except ValueError:
                    return None
        return None

    def post(self, request, *args, **kwargs):
        try:
            # Process both word audios and reading content audios
            word_audio_data = []
            reading_content_audio_data = []
            failed_files = []

            # Set batch size
            batch_size = 50  # Adjust based on your server capacity

            # Create a temporary directory to store audio files if using S3
            with tempfile.TemporaryDirectory() as temp_dir:
                # Process word audios in batches
                word_audio_count = WordContentAudios.objects.count()

                for offset in range(0, word_audio_count, batch_size):
                    # Get a batch of word audios
                    word_audios = WordContentAudios.objects.all()[
                        offset : offset + batch_size
                    ]

                    for audio in word_audios:
                        try:
                            # Get file path and handle S3 if necessary
                            try:
                                audio_file_path, file_key = self.get_file_path(
                                    audio.expert_audio, temp_dir
                                )
                                file_size_mb = self.get_file_size(
                                    file_key if self.use_s3 else audio_file_path
                                )
                            except Exception as e:
                                print(f"Error accessing audio file: {str(e)}")
                                failed_files.append(
                                    {
                                        "audio_id": audio.word_content.id
                                        if hasattr(audio, "word_content")
                                        and audio.word_content
                                        else None,
                                        "type": "Word Audio",
                                        "word_text": audio.word_content.word
                                        if hasattr(audio, "word_content")
                                        and audio.word_content
                                        else "N/A",
                                        "filename": str(audio.expert_audio),
                                        "error": f"Error accessing file: {str(e)}",
                                    }
                                )
                                continue

                            # Get LUFS measurement
                            lufs = self.get_lufs(audio_file_path)

                            if lufs is not None:
                                deviation = abs(lufs + 16)
                                status_value = (
                                    "Good" if deviation <= 2 else "Needs Adjustment"
                                )

                                word_audio_data.append(
                                    {
                                        "audio_id": audio.word_content.id,
                                        "word_text": audio.word_content.word
                                        if hasattr(audio, "word_content")
                                        and audio.word_content
                                        else "N/A",
                                        "filename": str(audio.expert_audio),
                                        "expert_name": audio.expert.expert_name
                                        if audio.expert
                                        else "Unknown",
                                        "lufs": lufs,
                                        "size_mb": file_size_mb,
                                        "status": status_value,
                                    }
                                )
                            else:
                                failed_files.append(
                                    {
                                        "audio_id": audio.word_content.id,
                                        "type": "Word Audio",
                                        "word_text": audio.word_content.word
                                        if hasattr(audio, "word_content")
                                        and audio.word_content
                                        else "N/A",
                                        "filename": str(audio.expert_audio),
                                        "size_mb": file_size_mb,
                                        "error": "LUFS value could not be determined",
                                    }
                                )
                        except Exception as e:
                            logger.error(
                                f"Error processing word audio {audio.id}: {str(e)}"
                            )
                            failed_files.append(
                                {
                                    "audio_id": audio.word_content.id
                                    if hasattr(audio, "word_content")
                                    and audio.word_content
                                    else None,
                                    "type": "Word Audio",
                                    "word_text": audio.word_content.word
                                    if hasattr(audio, "word_content")
                                    and audio.word_content
                                    else "N/A",
                                    "filename": str(audio.expert_audio),
                                    "error": str(e),
                                }
                            )

                # Process reading content audios in batches
                reading_audio_count = ReadingContentAudios.objects.count()

                for offset in range(0, reading_audio_count, batch_size):
                    # Get a batch of reading content audios
                    reading_content_audios = ReadingContentAudios.objects.all()[
                        offset : offset + batch_size
                    ]

                    for audio in reading_content_audios:
                        try:
                            # Get file path and handle S3 if necessary
                            try:
                                audio_file_path, file_key = self.get_file_path(
                                    audio.expert_audio, temp_dir
                                )
                                file_size_mb = self.get_file_size(
                                    file_key if self.use_s3 else audio_file_path
                                )
                            except Exception as e:
                                logger.error(f"Error accessing audio file: {str(e)}")
                                failed_files.append(
                                    {
                                        "audio_id": audio.reading_content.id
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else None,
                                        "type": "Reading Content Audio",
                                        "reading_content_title": audio.reading_content.title
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else "N/A",
                                        "filename": str(audio.expert_audio),
                                        "error": f"Error accessing file: {str(e)}",
                                    }
                                )
                                continue

                            # Get LUFS measurement
                            lufs = self.get_lufs(audio_file_path)

                            if lufs is not None:
                                deviation = abs(lufs + 16)
                                status_value = (
                                    "Good" if deviation <= 2 else "Needs Adjustment"
                                )

                                reading_content_audio_data.append(
                                    {
                                        "audio_id": audio.reading_content.id
                                        if hasattr(audio, "reading_content")
                                        else None,
                                        "reading_content_id": audio.reading_content.id
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else None,
                                        "reading_content_title": audio.reading_content.title
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else "N/A",
                                        "content": audio.reading_content.content
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else "N/A",
                                        "standard": audio.reading_content.standard.name
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        and audio.reading_content.standard
                                        else "N/A",
                                        "filename": str(audio.expert_audio),
                                        "lufs": lufs,
                                        "size_mb": file_size_mb,
                                        "status": status_value,
                                    }
                                )
                            else:
                                failed_files.append(
                                    {
                                        "audio_id": audio.reading_content.id
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else None,
                                        "type": "Reading Content Audio",
                                        "reading_content_title": audio.reading_content.title
                                        if hasattr(audio, "reading_content")
                                        and audio.reading_content
                                        else "N/A",
                                        "filename": str(audio.expert_audio),
                                        "size_mb": file_size_mb,
                                        "error": "LUFS value could not be determined",
                                    }
                                )
                        except Exception as e:
                            logger.error(
                                f"Error processing reading content audio {audio.id}: {str(e)}"
                            )
                            failed_files.append(
                                {
                                    "audio_id": audio.id,
                                    "type": "Reading Content Audio",
                                    "reading_content_title": audio.reading_content.title
                                    if hasattr(audio, "reading_content")
                                    and audio.reading_content
                                    else "N/A",
                                    "filename": str(audio.expert_audio),
                                    "error": str(e),
                                }
                            )

            # Generate Excel report
            return self.generate_excel_report(
                word_audio_data, reading_content_audio_data, failed_files
            )

        except Exception as e:
            logger.exception("Error in audio analysis")
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def generate_excel_report(
        self, word_audio_data, reading_content_audio_data, failed_files
    ):
        """Generate an Excel report with audio loudness analysis."""
        # Create a BytesIO object to store the Excel file
        output = BytesIO()

        # Create Excel writer object with engine_kwargs
        with pd.ExcelWriter(
            output,
            engine="xlsxwriter",
            engine_kwargs={"options": {"nan_inf_to_errors": True}},
        ) as writer:
            # Create a workbook
            workbook = writer.book

            # Define formats
            title_format = workbook.add_format(
                {"bold": True, "font_size": 14, "align": "center", "valign": "vcenter"}
            )

            header_format = workbook.add_format(
                {"bold": True, "bg_color": "#D7E4BC", "border": 1}
            )

            good_format = workbook.add_format({"bg_color": "#C6EFCE", "border": 1})

            adjustment_format = workbook.add_format(
                {"bg_color": "#FFEB9C", "border": 1}
            )

            error_format = workbook.add_format({"bg_color": "#FFC7CE", "border": 1})

            # FIRST SHEET: Word Audio
            if not word_audio_data:
                word_audio_data = []

            # Map existing data or create empty DataFrame with the required columns
            if word_audio_data:
                # Transform existing data to match the new column structure
                word_df = pd.DataFrame(
                    [
                        {
                            "audio_id": item.get("audio_id", ""),
                            "word": item.get("word_text", ""),
                            "expert_name": item.get("expert_name", "Not Specified"),
                            "lufs": item.get("lufs", 0),
                        }
                        for item in word_audio_data
                    ]
                )
            else:
                word_df = pd.DataFrame(
                    columns=["audio_id", "word", "expert_name", "lufs"]
                )

            # Replace NaN values
            for col in word_df.columns:
                if word_df[col].dtype == "object":
                    word_df[col] = word_df[col].fillna("")
                else:
                    word_df[col] = word_df[col].fillna(0)

            # Write the word audio sheet
            word_df.to_excel(writer, sheet_name="Word Audios", index=False)

            # Format the sheet
            word_sheet = writer.sheets["Word Audios"]

            # Add title
            word_sheet.merge_range("A1:D1", "Word Audio Files Analysis", title_format)

            # Format the header row
            for col_num, value in enumerate(word_df.columns.values):
                # Make column names more readable
                display_name = value.replace("_", " ").title()
                word_sheet.write(1, col_num, display_name, header_format)

            # Format rows based on LUFS deviation
            for row_num, row in word_df.iterrows():
                # Determine row format based on LUFS value
                deviation = abs(row.get("lufs", 0) + 16)  # How far from -16 LUFS
                row_format = good_format if deviation <= 2 else adjustment_format

                for col_num, col_name in enumerate(word_df.columns):
                    value = row[col_name]
                    # Format floating point values to 2 decimal places
                    if isinstance(value, float):
                        value = round(value, 2)
                    word_sheet.write(row_num + 2, col_num, value, row_format)

            # Adjust column widths
            word_sheet.set_column("A:A", 10)  # Audio ID
            word_sheet.set_column("B:B", 20)  # Word
            word_sheet.set_column("C:C", 25)  # Expert Name
            word_sheet.set_column("D:D", 10)  # LUFS

            # SECOND SHEET: Reading Content Audios
            if not reading_content_audio_data:
                reading_content_audio_data = []

            # Map existing data or create empty DataFrame with the required columns
            if reading_content_audio_data:
                # Transform existing data to match the new column structure
                reading_df = pd.DataFrame(
                    [
                        {
                            "reading_content_id": item.get("reading_content_id", ""),
                            "title": item.get("reading_content_title", ""),
                            "content": item.get(
                                "content", "Not Available"
                            ),  # You may need to add this to your data collection
                            "expert_audio": item.get("filename", ""),
                            "lufs": item.get("lufs", 0),
                        }
                        for item in reading_content_audio_data
                    ]
                )
            else:
                reading_df = pd.DataFrame(
                    columns=[
                        "reading_content_id",
                        "title",
                        "content",
                        "expert_audio",
                        "lufs",
                    ]
                )

            # Replace NaN values
            for col in reading_df.columns:
                if reading_df[col].dtype == "object":
                    reading_df[col] = reading_df[col].fillna("")
                else:
                    reading_df[col] = reading_df[col].fillna(0)

            # Write the reading content sheet
            reading_df.to_excel(
                writer, sheet_name="Reading Content Audios", index=False
            )

            # Format the sheet
            reading_sheet = writer.sheets["Reading Content Audios"]

            # Add title
            reading_sheet.merge_range(
                "A1:E1", "Reading Content Audio Files Analysis", title_format
            )

            # Format the header row
            for col_num, value in enumerate(reading_df.columns.values):
                # Make column names more readable
                display_name = value.replace("_", " ").title()
                reading_sheet.write(1, col_num, display_name, header_format)

            # Format rows based on LUFS deviation
            for row_num, row in reading_df.iterrows():
                # Determine row format based on LUFS value
                deviation = abs(row.get("lufs", 0) + 16)  # How far from -16 LUFS
                row_format = good_format if deviation <= 2 else adjustment_format

                for col_num, col_name in enumerate(reading_df.columns):
                    value = row[col_name]
                    # Format floating point values to 2 decimal places
                    if isinstance(value, float):
                        value = round(value, 2)
                    reading_sheet.write(row_num + 2, col_num, value, row_format)

            # Adjust column widths
            reading_sheet.set_column("A:A", 15)  # Reading Content ID
            reading_sheet.set_column("B:B", 30)  # Title
            reading_sheet.set_column("C:C", 40)  # Content
            reading_sheet.set_column("D:D", 30)  # Expert Audio
            reading_sheet.set_column("E:E", 10)  # LUFS

            # Create failed files sheet (only if there are failed files)
            if failed_files:
                failed_df = pd.DataFrame(failed_files)

                # Replace NaN values
                for col in failed_df.columns:
                    if failed_df[col].dtype == "object":
                        failed_df[col] = failed_df[col].fillna("")
                    else:
                        failed_df[col] = failed_df[col].fillna(0)

                failed_df.to_excel(writer, sheet_name="Failed Files", index=False)

                # Format the failed files sheet
                failed_sheet = writer.sheets["Failed Files"]

                # Add title
                failed_sheet.merge_range(
                    "A1:F1", "Files With Processing Errors", title_format
                )

                # Format the header row
                for col_num, value in enumerate(failed_df.columns.values):
                    # Make column names more readable
                    display_name = value.replace("_", " ").title()
                    failed_sheet.write(1, col_num, display_name, header_format)

                # Format rows
                for row_num, row in failed_df.iterrows():
                    for col_num, col_name in enumerate(failed_df.columns):
                        value = row[col_name]
                        failed_sheet.write(row_num + 2, col_num, value, error_format)

                # Adjust column widths
                failed_sheet.set_column("A:A", 10)  # Audio ID
                failed_sheet.set_column("B:B", 15)  # Type
                failed_sheet.set_column("C:C", 30)  # Word/Reading Content Title
                failed_sheet.set_column("D:D", 30)  # Filename
                failed_sheet.set_column("E:E", 10)  # Size (if available)
                failed_sheet.set_column("F:F", 40)  # Error message

        # Get the Excel data and return as a response
        output.seek(0)

        # Create filename
        filename = "audio_analysis_report.xlsx"

        response = HttpResponse(
            output.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ImageContentUploadView(APIView):
    parser_classes = (MultiPartParser, FormParser)
    permission_classes = []

    def clean_text_field(self, value, max_length=100):
        """Clean text fields and ensure they don't exceed max_length"""
        if pd.isna(value):
            return ""
        cleaned = str(value).strip().lower()
        cleaned = "".join(char for char in cleaned if char.isprintable())
        return cleaned[:max_length]

    def process_excel_data(self, excel_file):
        """Process Excel file and return DataFrame with standardized columns"""
        try:
            df = pd.read_excel(excel_file)

            logger.debug(f"Original columns: {df.columns.tolist()}")
            logger.debug(f"Sample row: {df.iloc[0].to_dict()}")

            df.columns = [str(col) for col in df.columns]
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

            column_mapping = {
                "title": "title",
                "content_type": "content_type",
                "content": "content",
                "sequence_number": "sequence_number",
                "standard": "standard",
                "wcpm": "wcpm",
                "image_count": "image_count",
                "high_res_1": "high_res_1",
                "med_res_1": "med_res_1",
                "low_res_1": "low_res_1",
                "high_res_2": "high_res_2",
                "med_res_2": "med_res_2",
                "low_res_2": "low_res_2",
            }

            df.rename(columns=column_mapping, inplace=True)

            for col in [
                "title",
                "content_type",
                "standard",
                "high_res_1",
                "med_res_1",
                "low_res_1",
                "high_res_2",
                "med_res_2",
                "low_res_2",
            ]:
                if col in df.columns:
                    df[col] = df[col].apply(self.clean_text_field)

            logger.debug(f"Processed columns: {df.columns.tolist()}")
            logger.debug(f"Processed sample row: {df.iloc[0].to_dict()}")

            return df
        except Exception as e:
            logger.error(f"Error processing Excel file: {str(e)}", exc_info=True)
            raise ValueError(f"Error processing Excel file: {str(e)}")

    def extract_image_files(self, zip_file):
        """Extract image files from zip and return dictionary of filenames"""
        image_files = {}
        try:
            with ZipFile(zip_file) as zip_ref:
                all_files = zip_ref.namelist()
                logger.info(f"Files in ZIP: {all_files}")

                for filename in all_files:
                    if filename.lower().endswith((".jpg", ".jpeg", ".png", ".gif")):
                        clean_filename = os.path.basename(filename).lower()
                        name_without_ext = os.path.splitext(clean_filename)[0]
                        image_files[clean_filename] = {
                            "original_name": filename,
                            "content": zip_ref.read(filename),
                        }
                        image_files[name_without_ext] = {
                            "original_name": filename,
                            "content": zip_ref.read(filename),
                        }

                logger.info(f"Found {len(image_files)} image files")
        except Exception as e:
            logger.error(f"Error extracting ZIP file: {str(e)}")
            raise

        return image_files

    def post(self, request, *args, **kwargs):
        """Handle bulk upload of content with image files from ZIP."""
        try:
            excel_file = request.FILES.get("excel_file")
            image_zip = request.FILES.get("image_files")

            if not excel_file or not image_zip:
                return Response(
                    {"error": "Both excel_file and image_files (ZIP) are required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            df = self.process_excel_data(excel_file)
            logger.info(f"Excel data loaded: {len(df)} rows")

            required_columns = [
                "title",
                "image_count",
                "high_res_1",
                "med_res_1",
                "low_res_1",
            ]
            missing_columns = [col for col in required_columns if col not in df.columns]

            if missing_columns:
                return Response(
                    {
                        "error": f'Missing required columns in Excel file: {", ".join(missing_columns)}'
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            image_files = self.extract_image_files(image_zip)
            print(f"Available image files: {list(image_files.keys())}")

            results = []

            # Process each row in its own transaction
            for _, row in df.iterrows():
                row_result = self.process_single_row(row, image_files)
                results.append(row_result)

            return Response(
                {"message": "Processing completed successfully", "results": results},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            logger.error(f"Error in bulk upload: {str(e)}", exc_info=True)
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def process_single_row(self, row, image_files):
        """Process a single row with its own transaction"""
        try:
            with transaction.atomic():
                logger.debug(f"Processing row data: {row.to_dict()}")

                reading_content = ReadingContent.objects.get(
                    title=self.clean_text_field(row["title"])
                )

                row["image_count"] = int(str(row["image_count"]).strip())

                image_sets = []

                if not pd.isna(row["high_res_1"]):
                    image_sets.append(
                        {
                            "set_number": 1,
                            "high_res": row["high_res_1"],
                            "med_res": row["med_res_1"],
                            "low_res": row["low_res_1"],
                        }
                    )

                if (
                    row["image_count"] > 1
                    and "high_res_2" in row
                    and not pd.isna(row["high_res_2"])
                ):
                    image_sets.append(
                        {
                            "set_number": 2,
                            "high_res": row["high_res_2"],
                            "med_res": row["med_res_2"],
                            "low_res": row["low_res_2"],
                        }
                    )

                images_processed, images_skipped, images_missing = [], [], []

                for image_set in image_sets:
                    set_num = image_set["set_number"]
                    word_index = 1 if set_num == 1 else 2

                    high_res_filename = image_set["high_res"].strip().lower()
                    med_res_filename = (
                        image_set["med_res"].strip().lower()
                        if image_set["med_res"]
                        else None
                    )
                    low_res_filename = (
                        image_set["low_res"].strip().lower()
                        if image_set["low_res"]
                        else None
                    )

                    if high_res_filename not in image_files:
                        images_missing.append(high_res_filename)
                        continue

                    high_res_data = image_files[high_res_filename]
                    high_res_saved_path = default_storage.save(
                        high_res_data["original_name"],
                        ContentFile(high_res_data["content"]),
                    )
                    images_processed.append(high_res_filename)

                    med_res_saved_path = None
                    if med_res_filename and med_res_filename in image_files:
                        med_res_data = image_files[med_res_filename]
                        med_res_saved_path = default_storage.save(
                            med_res_data["original_name"],
                            ContentFile(med_res_data["content"]),
                        )
                        images_processed.append(med_res_filename)

                    low_res_saved_path = None
                    if low_res_filename and low_res_filename in image_files:
                        low_res_data = image_files[low_res_filename]
                        low_res_saved_path = default_storage.save(
                            low_res_data["original_name"],
                            ContentFile(low_res_data["content"]),
                        )
                        images_processed.append(low_res_filename)

                    ReadingContentImages.objects.create(
                        reading_content=reading_content,
                        word_index=word_index,
                        high_resolution=high_res_saved_path,
                        medium_resolution=med_res_saved_path,
                        low_resolution=low_res_saved_path,
                    )

                return {
                    "title": row["title"],
                    "image_status": "processed",
                    "images_found": images_processed,
                    "images_skipped": images_skipped,
                    "images_missing": images_missing,
                }

        except Exception as e:
            logger.error(f"Error processing row: {str(e)}", exc_info=True)
            return {
                "title": row.get("title", "Unknown"),
                "image_status": "error",
                "error": str(e),
            }


class BulkDeleteReadingContentImagesView(APIView):

    parser_classes = (MultiPartParser, FormParser)
    permission_classes = [AllowAny]

    def process_excel_data(self, excel_file):
        """Process Excel file and extract reading content titles"""
        try:
            df = pd.read_excel(excel_file)
            # Clean column names - remove spaces and convert to lowercase
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
            logger.debug(f"Original columns: {df.columns.tolist()}")

            # Check if title column exists
            if "title_name" not in df.columns and "title" not in df.columns:
                raise ValueError(
                    "Excel file must contain a 'title_name' or 'title' column"
                )

            # Get the title column
            title_column = "title_name" if "title_name" in df.columns else "title"

            # Extract titles, clean them and remove duplicates
            titles = (
                df[title_column]
                .apply(lambda x: str(x).strip() if not pd.isna(x) else "")
                .tolist()
            )
            titles = [title for title in titles if title]  # Remove empty strings

            logger.info(f"Found {len(titles)} titles to process")
            return titles

        except Exception as e:
            logger.error(f"Error processing Excel file: {str(e)}", exc_info=True)
            raise ValueError(f"Error processing Excel file: {str(e)}")

    def delete_s3_files(self, image_files):
        try:
            # Get S3 client
            s3 = boto3.client(
                "s3",
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=getattr(settings, "AWS_S3_REGION_NAME", None),
            )

            bucket_name = settings.AWS_STORAGE_BUCKET_NAME

            # S3 requires the key without the bucket name prefix
            def get_s3_key(filename):
                if not filename:
                    return None
                # Remove any leading slash
                if filename.startswith("/"):
                    filename = filename[1:]
                return filename

            # Collect all keys to delete
            keys_to_delete = []
            for image_data in image_files:
                image, file_type = image_data
                file_field = getattr(image, file_type)
                if file_field and file_field.name:
                    key = get_s3_key(file_field.name)
                    if key:
                        keys_to_delete.append({"Key": key})

            # Delete files in batches (S3 allows up to 1000 keys per request)
            delete_results = []
            for i in range(0, len(keys_to_delete), 1000):
                batch = keys_to_delete[i : i + 1000]
                if batch:  # Make sure batch is not empty
                    try:
                        response = s3.delete_objects(
                            Bucket=bucket_name, Delete={"Objects": batch}
                        )
                        delete_results.append(response)
                        logger.info(f"Deleted batch of {len(batch)} files from S3")
                    except Exception as e:
                        logger.error(
                            f"Error deleting batch from S3: {str(e)}", exc_info=True
                        )

            return delete_results

        except Exception as e:
            logger.error(f"Error initializing S3 client: {str(e)}", exc_info=True)
            return None

    def post(self, request, *args, **kwargs):
        """Handle deletion of reading content images based on titles from Excel."""
        try:
            excel_file = request.FILES.get("excel_file")

            if not excel_file:
                return Response(
                    {"error": "Excel file is required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Process Excel data to get titles
            titles = self.process_excel_data(excel_file)

            if not titles:
                return Response(
                    {
                        "message": "No valid titles found in the Excel file",
                        "titles_processed": 0,
                        "images_deleted": 0,
                    },
                    status=status.HTTP_200_OK,
                )

            deleted_count = 0
            not_found = []
            deletion_details = []
            all_image_files = []  # To collect all image files for S3 bulk deletion

            with transaction.atomic():
                for title in titles:
                    try:
                        # Find reading content by title
                        reading_content = ReadingContent.objects.filter(
                            title__iexact=title
                        ).first()

                        if not reading_content:
                            not_found.append(title)
                            continue

                        # Get all images associated with this reading content
                        images = ReadingContentImages.objects.filter(
                            reading_content=reading_content
                        )

                        if not images.exists():
                            deletion_details.append(
                                {
                                    "title": title,
                                    "content_id": reading_content.id,
                                    "status": "no_images_found",
                                    "images_deleted": 0,
                                }
                            )
                            continue

                        # Count images before deletion
                        image_count = images.count()

                        # Collect image files for S3 deletion
                        for image in images:
                            if image.high_resolution:
                                all_image_files.append((image, "high_resolution"))
                            if image.medium_resolution:
                                all_image_files.append((image, "medium_resolution"))
                            if image.low_resolution:
                                all_image_files.append((image, "low_resolution"))

                        # Delete image records from database
                        images.delete()

                        deleted_count += image_count
                        deletion_details.append(
                            {
                                "title": title,
                                "content_id": reading_content.id,
                                "status": "deleted",
                                "images_deleted": image_count,
                            }
                        )

                        logger.info(
                            f"Deleted {image_count} image records for reading content: {title} (ID: {reading_content.id})"
                        )

                    except Exception as e:
                        logger.error(
                            f"Error deleting images for reading content '{title}': {str(e)}",
                            exc_info=True,
                        )
                        deletion_details.append(
                            {"title": title, "status": "error", "error": str(e)}
                        )

                # Delete all S3 files after database records are deleted
                s3_results = None
                if all_image_files:
                    try:
                        s3_results = self.delete_s3_files(all_image_files)
                        logger.info(
                            f"S3 file deletion completed for {len(all_image_files)} files"
                        )
                    except Exception as e:
                        logger.error(
                            f"Error during S3 file deletion: {str(e)}", exc_info=True
                        )

            return Response(
                {
                    "message": "Image deletion process completed",
                    "titles_processed": len(titles),
                    "images_deleted": deleted_count,
                    "content_not_found": not_found,
                    "deletion_details": deletion_details,
                    "s3_deletion_details": s3_results,
                },
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            logger.error(f"Validation error in bulk image deletion: {str(e)}")
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error in bulk image deletion: {str(e)}", exc_info=True)
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class UserBulkUploadView(APIView):
    """
    Handles bulk user and student data upload from an Excel file.
    After processing, it returns an Excel file with the results,
    including usernames and passwords for created users.
    """

    parser_classes = (MultiPartParser, FormParser)

    @staticmethod
    def str_to_bool(value):
        return str(value).strip().lower() in ["true", "1", "yes"]

    def clean_name_parts(self, full_name):
        """Splits a full name into cleaned, lowercased parts."""
        return [part.strip().lower() for part in full_name.split() if part.strip()]

    def get_related_instance(self, model, field_name, value):
        """
        Retrieves a related model instance by its name.
        Raises a ValueError if the instance is not found.
        """
        try:
            instance = model.objects.get(name__iexact=str(value).strip())
            return instance
        except model.DoesNotExist:
            raise ValueError(f"{model.__name__} not found for {field_name}: '{value}'")

    def get_section_instance(self, school_branch, standard, section_name):
        """
        Retrieves a Section instance based on branch, standard, and section name.
        """
        cleaned_name = str(section_name).strip().replace('"', "").replace("'", "")
        try:
            return Section.objects.get(
                school_branch=school_branch,
                standard=standard,
                name__iexact=cleaned_name,
            )
        except Section.MultipleObjectsReturned:
            raise ValueError(
                f"Multiple Sections found for branch '{school_branch}', standard '{standard}', section '{cleaned_name}'"
            )
        except Section.DoesNotExist:
            raise ValueError(
                f"Section not found for branch '{school_branch}', standard '{standard}', section '{cleaned_name}'"
            )

    def generate_username(self, name_parts):
        """
        Generates a unique username from name parts, avoiding common names and
        ensuring uniqueness by appending a number.
        """
        for part in name_parts:
            if len(part) < 3 or part in COMMON_NAMES:
                continue

            # Find existing usernames starting with this part followed by digits.
            existing = User.objects.filter(
                username__regex=rf"^{part}[1-9][0-9]*$"
            ).values_list("username", flat=True)

            # Extract the numeric suffixes.
            numbers = []
            for uname in existing:
                suffix = uname.replace(part, "")
                if suffix.isdigit():
                    numbers.append(int(suffix))

            next_number = (max(numbers) + 1) if numbers else 1

            # Avoid generating a number with '0' in it.
            while "0" in str(next_number):
                next_number += 1

            new_username = f"{part}{next_number}"
            if not User.objects.filter(username=new_username).exists():
                return new_username

        raise ValueError(
            f"Could not generate a unique username for name parts: {name_parts}"
        )

    def generate_password(self, username):
        """
        Generates a password using the first 4 letters of the username and 4 random digits.
        It avoids using '0' or any digit already present in the username.
        """
        prefix = username[:4]
        forbidden_digits = set(username) | {"0"}
        available_digits = [d for d in string.digits if d not in forbidden_digits]

        # Fallback if too many digits are forbidden.
        if len(available_digits) < 4:
            available_digits = [d for d in string.digits if d != "0"]

        digits = "".join(random.choices(available_digits, k=4))
        return prefix + digits

    def process_excel_data(self, excel_file):
        """
        Reads an Excel file into a pandas DataFrame, cleans column names,
        and validates the presence of required columns.
        """
        try:
            df = pd.read_excel(excel_file)
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
            required_columns = {"full_name"}
            if not required_columns.issubset(df.columns):
                missing = required_columns - set(df.columns)
                raise ValueError(f"Missing required columns: {missing}")

            # Clean up numeric-like string columns
            for col in ["actual_standard", "reading_standard", "section"]:
                if col in df.columns:
                    df[col] = df[col].apply(
                        lambda x: str(int(x)).strip()
                        if pd.notnull(x) and str(x).replace(".0", "").isdigit()
                        else str(x).strip()
                    )

            return df
        except Exception as e:
            raise ValueError(f"Error processing Excel file: {str(e)}")

    def post(self, request, *args, **kwargs):
        """
        Handles the POST request for bulk user upload.
        Processes the uploaded Excel file and returns another Excel file with the results.
        """
        excel_file = request.FILES.get("excel_file")
        if not excel_file:
            return Response(
                {"error": "excel_file is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            df = self.process_excel_data(excel_file)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        results = []
        for index, row in df.iterrows():
            full_name = str(row.get("full_name", "")).strip()
            row_data = {
                "full_name": full_name,
                "username": "",
                "password": "",
                "status": "failed",
                "error": "",
                "actual_school": str(row.get("school_name", "")).strip(),
                "pause_account": str(row.get("pause_account", "")).strip(),
            }

            try:
                with transaction.atomic():
                    if not full_name:
                        raise ValueError("Empty full_name")

                    name_parts = self.clean_name_parts(full_name)
                    if not name_parts:
                        raise ValueError("Invalid name format")

                    username = self.generate_username(name_parts)
                    password = self.generate_password(username)

                    user = User.objects.create(username=username, name=full_name)
                    user.set_password(password)
                    user.save()
                    school = self.get_related_instance(
                        School, "school_name", row["school_name"]
                    )
                    branch = self.get_related_instance(
                        SchoolBranch, "school_branch", row["school_branch"]
                    )
                    standard = self.get_related_instance(
                        Standard, "actual_standard", row["actual_standard"]
                    )
                    reading_standard = self.get_related_instance(
                        Standard, "reading_standard", row["reading_standard"]
                    )
                    section = self.get_section_instance(
                        school_branch=branch,
                        standard=standard,
                        section_name=row["section"],
                    )
                    wcpm = (
                        float(row.get("wcpm", 0)) if pd.notnull(row.get("wcpm")) else 0
                    )
                    Student.objects.create(
                        user=user,
                        school=school,
                        actual_school=str(row["school_name"]).strip(),
                        school_branch=branch,
                        standard=standard,
                        reading_standard=reading_standard,
                        section=section,
                        is_paused=self.str_to_bool(row_data["pause_account"]),
                        avg_wcpm=wcpm,
                    )

                    row_data.update(
                        {
                            "username": username,
                            "password": password,
                            "status": "created",
                        }
                    )

            except Exception as e:
                logger.error(
                    f"Failed to process row for {full_name} (Row {index+2}): {str(e)}"
                )
                row_data["error"] = str(e)

            results.append(row_data)

        try:
            results_df = pd.DataFrame(results)
            results_df = results_df[
                [
                    "full_name",
                    "username",
                    "password",
                    "actual_school",
                    "pause_account",
                    "status",
                    "error",
                ]
            ]
            excel_buffer = io.BytesIO()
            results_df.to_excel(excel_buffer, index=False)
            excel_buffer.seek(0)
            response = HttpResponse(
                excel_buffer,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            response[
                "Content-Disposition"
            ] = 'attachment; filename="bulk_upload_results.xlsx"'

            return response

        except Exception as e:
            logger.error(f"Error generating Excel response: {str(e)}", exc_info=True)
            return Response(
                {"error": f"Failed to generate Excel report: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

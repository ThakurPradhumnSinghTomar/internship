import gc
import logging
from io import BytesIO
from typing import Dict, List, Optional, Tuple

import pandas as pd
from django.db import transaction
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.assignment.models import (
    ReadingContent,
    ReadingContentWordsMapping,
    WordContent,
)

logger = logging.getLogger(__name__)


class POSContextAnalyzer:
    """Lightweight POS analyzer without NLTK dependencies."""

    def __init__(self):
        pass

    def get_context_pos(self, word: str, sentence: str, word_index: int) -> str:
        """Simple rule-based POS detection without NLTK."""
        words = sentence.split()

        if word_index >= len(words):
            return "general"

        word_lower = word.lower()
        prev_word = words[word_index - 1].lower() if word_index > 0 else ""
        next_word = words[word_index + 1].lower() if word_index < len(words) - 1 else ""

        # --- Special handling for "the" ---
        if word_lower == "the":
            if not next_word:
                return "determiner"

            # Words that *sound like vowels* even if they start with consonants
            vowel_sound_exceptions = {"hour", "honest", "heir", "honor"}
            # Words that *sound like consonants* even if they start with vowels
            consonant_sound_exceptions = {
                "university",
                "unit",
                "european",
                "useful",
                "one",
                "once",
            }

            first_letter = next_word[0] if next_word else ""

            # Apply logic exactly as SQL script
            if next_word in vowel_sound_exceptions:
                return "hetero2"  # 'thee'
            elif next_word in consonant_sound_exceptions:
                return "hetero1"  # 'thuh'
            elif first_letter in ("a", "e", "i", "o", "u"):
                return "hetero2"  # 'thee'
            else:
                return "hetero1"  # 'thuh'

        # --- Normal POS logic ---
        determiners = {
            "the",
            "a",
            "an",
            "this",
            "that",
            "these",
            "those",
            "my",
            "your",
            "his",
            "her",
        }
        auxiliary_verbs = {
            "is",
            "am",
            "are",
            "was",
            "were",
            "been",
            "being",
            "have",
            "has",
            "had",
            "do",
            "does",
            "did",
        }
        prepositions = {
            "in",
            "on",
            "at",
            "by",
            "for",
            "with",
            "from",
            "to",
            "of",
            "about",
            "into",
            "through",
        }
        conjunctions = {"and", "but", "or", "nor", "yet", "so", "for"}

        # Conjunction check
        if word_lower in conjunctions:
            return "conjunction"

        # Preposition check
        if word_lower in prepositions:
            return "preposition"

        # Determiner check
        if word_lower in determiners:
            return "determiner"

        # Noun patterns
        if prev_word in determiners or prev_word in prepositions:
            return "noun1"

        # Verb patterns
        if prev_word in auxiliary_verbs:
            return "verb1"
        elif next_word in prepositions and word_lower.endswith("ed"):
            return "verb2"

        # Suffix-based heuristics
        if word_lower.endswith("ing"):
            return "verb1"
        elif word_lower.endswith("ed"):
            return "verb2"
        elif word_lower.endswith("ly"):
            return "adverb"
        elif word_lower.endswith(("tion", "ness", "ment")):
            return "noun1"
        elif word_lower.endswith(("ous", "ful", "less")):
            return "adjective"

        return "general"


class ReadingContentWordMappingView(APIView):
    """Memory-optimized version for t2.micro with Excel upload support."""

    permission_classes = [AllowAny]

    def __init__(self):
        super().__init__()
        self.pos_analyzer = POSContextAnalyzer()

    def clean_word(self, word: str) -> tuple[str, str]:
        """Clean and normalize word for matching."""
        # Remove surrounding quotes
        if (word.startswith("'") and word.endswith("'")) or (
            word.startswith('"') and word.endswith('"')
        ):
            word = word[1:-1]

        word = word.lower().strip()
        word = word.replace("'", "'")

        word_with_apostrophes = "".join(
            c for c in word if c.isalnum() or c in ["'", "-"]
        )
        simplified_word = "".join(c for c in word if c.isalnum() or c == "-")

        return word_with_apostrophes, simplified_word

    def get_target_textbook_titles(self, request) -> Optional[list[str]]:
        """Extract textbook titles from uploaded Excel file."""
        try:
            excel_file = request.FILES.get("textbook_list")
            if not excel_file:
                return None

            # Read only the first column with titles
            df = pd.read_excel(
                excel_file, usecols=[0], nrows=1000
            )  # Limit rows for safety

            # Get the first column (assumed to be textbook titles)
            titles = df.iloc[:, 0].dropna().unique().tolist()

            logger.info(f"Processing {len(titles)} textbooks from uploaded file")
            return titles

        except Exception as e:
            logger.error(f"Error reading Excel file: {str(e)}")
            return None

    def build_word_content_index_streaming(self) -> tuple[dict, dict]:
        """Build word indexes with minimal memory footprint."""
        exact_match_index = {}
        simplified_index = {}

        # Process in very small chunks
        chunk_size = 200
        word_contents = WordContent.objects.only(
            "id", "word", "part_of_speech"
        ).iterator(chunk_size=chunk_size)

        for wc in word_contents:
            word_lower = wc.word.lower()
            simplified = "".join(c for c in word_lower if c.isalnum() or c == "-")

            # Store only essential data
            wc_data = {"id": wc.id, "word": word_lower, "pos": wc.part_of_speech}

            if word_lower not in exact_match_index:
                exact_match_index[word_lower] = []
            exact_match_index[word_lower].append(wc_data)

            if simplified != word_lower:
                if simplified not in simplified_index:
                    simplified_index[simplified] = []
                simplified_index[simplified].append(wc_data)

        return exact_match_index, simplified_index

    def select_best_word_content(
        self, word: str, context: str, word_index: int, available_contents: list[dict]
    ) -> Optional[dict]:
        """Select best WordContent based on context."""
        if not available_contents:
            return None

        # Detect POS from context
        detected_pos = self.pos_analyzer.get_context_pos(word, context, word_index)

        # Look for exact POS match
        for wc in available_contents:
            if wc["pos"] == detected_pos:
                return wc

        # Fallback to general
        for wc in available_contents:
            if wc["pos"] == "general":
                return wc

        return available_contents[0]

    def process_single_reading_content(
        self, rc, exact_index: dict, simplified_index: dict, existing_mappings: set
    ) -> tuple[list, list, list]:
        """Process one reading content at a time to minimize memory."""
        mappings_to_create = []
        unmapped_reports = []
        ambiguous_pos_reports = []

        words = rc.content.split()

        for idx, raw_word in enumerate(words):
            word_clean, word_simplified = self.clean_word(raw_word)

            if not word_clean:
                continue

            # Check existing mapping
            if (rc.id, idx) in existing_mappings:
                continue

            # Find matches
            matches = (
                exact_index.get(word_clean)
                or exact_index.get(word_simplified)
                or simplified_index.get(word_simplified)
            )

            if not matches:
                unmapped_reports.append(
                    {
                        # 'reading_content_id': rc.id,
                        "reading_content_title": rc.title,
                        "word": word_clean,
                        "index": idx,
                    }
                )
                continue

            # Select best match
            selected_wc = self.select_best_word_content(
                word_clean, rc.content, idx, matches
            )

            if selected_wc:
                mappings_to_create.append(
                    {"rc_id": rc.id, "index": idx, "wc_id": selected_wc["id"]}
                )

                if len(matches) > 1:
                    pos_list = list({wc["pos"] for wc in matches})
                    if len(pos_list) > 1:
                        ambiguous_pos_reports.append(
                            {
                                # 'reading_content_id': rc.id,
                                "reading_content_title": rc.title,
                                "word": word_clean,
                                "index": idx,
                                "available_pos": pos_list,
                                "selected_pos": selected_wc["pos"],
                            }
                        )

        return mappings_to_create, unmapped_reports, ambiguous_pos_reports

    def post(self, request, *args, **kwargs):
        """Main processing endpoint optimized for t2.micro."""
        try:
            format_type = request.data.get("format", "excel")

            # Get target textbook titles from uploaded file
            target_titles = self.get_target_textbook_titles(request)

            # Build query for reading contents
            query = ReadingContent.objects.only("id", "title", "content")

            if target_titles:
                # Process only specified textbooks
                query = query.filter(title__in=target_titles)
                logger.info(f"Filtering to {len(target_titles)} specific textbooks")

            reading_count = query.count()

            if reading_count == 0:
                return Response(
                    {"error": "No matching reading content found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            logger.info(f"Processing {reading_count} reading contents")

            # Build indexes
            exact_index, simplified_index = self.build_word_content_index_streaming()

            # Force garbage collection
            gc.collect()

            # Load existing mappings as a set for fast lookup
            existing_mappings = set(
                ReadingContentWordsMapping.objects.filter(
                    reading_content_id__in=query.values_list("id", flat=True)
                ).values_list("reading_content_id", "index")
            )

            # Process one at a time
            all_unmapped = []
            all_ambiguous = []
            total_processed = 0

            # Process in small batches to commit periodically
            batch_size = 10
            current_batch = []

            for rc in query.iterator(chunk_size=1):
                mappings, unmapped, ambiguous = self.process_single_reading_content(
                    rc, exact_index, simplified_index, existing_mappings
                )

                current_batch.extend(mappings)
                all_unmapped.extend(unmapped)
                all_ambiguous.extend(ambiguous)
                total_processed += len(mappings)

                # Commit in small batches
                if len(current_batch) >= batch_size:
                    with transaction.atomic():
                        objs = [
                            ReadingContentWordsMapping(
                                reading_content_id=m["rc_id"],
                                index=m["index"],
                                word_content_id=m["wc_id"],
                            )
                            for m in current_batch
                        ]
                        ReadingContentWordsMapping.objects.bulk_create(
                            objs, batch_size=batch_size, ignore_conflicts=True
                        )
                    current_batch = []
                    gc.collect()  # Clean up after each batch

            # Save remaining
            if current_batch:
                with transaction.atomic():
                    objs = [
                        ReadingContentWordsMapping(
                            reading_content_id=m["rc_id"],
                            index=m["index"],
                            word_content_id=m["wc_id"],
                        )
                        for m in current_batch
                    ]
                    ReadingContentWordsMapping.objects.bulk_create(
                        objs, batch_size=batch_size, ignore_conflicts=True
                    )

            # Generate summary
            summary = {
                "total_processed": total_processed,
                "unmapped_words": len(all_unmapped),
                "ambiguous_pos": len(all_ambiguous),
                "unique_unmapped": len({u["word"] for u in all_unmapped}),
                "reading_contents_processed": reading_count,
            }

            if format_type == "json":
                return Response(
                    {
                        "summary": summary,
                        "unmapped_sample": all_unmapped[:50],
                        "ambiguous_sample": all_ambiguous[:50],
                    },
                    status=status.HTTP_200_OK,
                )
            else:
                return self.generate_excel_report(all_unmapped, all_ambiguous, summary)

        except Exception as e:
            logger.error(f"Error in word mapping: {str(e)}", exc_info=True)
            return Response(
                {"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def generate_excel_report(self, unmapped, ambiguous, summary):
        """Generate lightweight Excel report."""
        output = BytesIO()

        with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
            # Summary sheet
            summary_df = pd.DataFrame([summary])
            summary_df.to_excel(writer, sheet_name="Summary", index=False)

            # Unmapped words (limit to prevent memory issues)
            if unmapped:
                unmapped_df = pd.DataFrame(unmapped[:1000])
                unmapped_df.to_excel(writer, sheet_name="Unmapped Words", index=False)

            # Ambiguous POS
            if ambiguous:
                ambiguous_df = pd.DataFrame(ambiguous[:1000])
                ambiguous_df.to_excel(
                    writer, sheet_name="POS Disambiguation", index=False
                )

        output.seek(0)
        response = HttpResponse(
            output.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response[
            "Content-Disposition"
        ] = 'attachment; filename="word_mapping_analysis.xlsx"'
        return response

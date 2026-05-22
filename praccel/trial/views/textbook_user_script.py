import io
import random
import string
import logging

import pandas as pd

from django.db import transaction
from django.http import HttpResponse
from django.contrib.auth import get_user_model

from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from rest_framework import status

from praccel.school.models import Textbook
from praccel.users.models import TextbookHelpUser
from praccel.assignment.models import Expert

logger = logging.getLogger(__name__)
User = get_user_model()

# must be lowercase (matches clean_name_parts)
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
    "mahammad",
    "muhammed",
    "mahamad",
    "mohamed",
    "mohd",
    "muhd",
    "ahmd",
}


class UserTextbookHelpBulkUploadView(APIView):
    """
    Bulk upload Textbook Help users from Excel.
    Creates User + TextbookHelpUser and attaches Textbooks and Expert.
    Returns Excel with generated credentials and status.
    """

    parser_classes = (MultiPartParser, FormParser)

    # ---------- helpers (UNCHANGED LOGIC) ----------

    @staticmethod
    def str_to_bool(value):
        return str(value).strip().lower() in ["true", "1", "yes"]

    def clean_name_parts(self, full_name):
        return [p.strip().lower() for p in full_name.split() if p.strip()]

    def generate_username(self, name_parts):
        for part in name_parts:
            if len(part) < 3 or part in COMMON_NAMES:
                continue

            existing = User.objects.filter(
                username__regex=rf"^{part}[1-9][0-9]*$"
            ).values_list("username", flat=True)

            numbers = []
            for uname in existing:
                suffix = uname.replace(part, "")
                if suffix.isdigit():
                    numbers.append(int(suffix))

            next_number = (max(numbers) + 1) if numbers else 1
            while "0" in str(next_number):
                next_number += 1

            username = f"{part}{next_number}"
            if not User.objects.filter(username=username).exists():
                return username

        raise ValueError(f"Could not generate username for {name_parts}")

    def generate_password(self, username):
        prefix = username[:4]
        forbidden = set(username) | {"0"}
        digits = [d for d in string.digits if d not in forbidden]

        if len(digits) < 4:
            digits = [d for d in string.digits if d != "0"]

        return prefix + "".join(random.choices(digits, k=4))

    def process_excel(self, excel_file):
        df = pd.read_excel(excel_file)
        df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

        if "full_name" not in df.columns:
            raise ValueError("Missing required column: full_name")

        return df

    def get_expert(self, expert_name):
        if not expert_name:
            return None
        try:
            return Expert.objects.get(
                expert_name__iexact=str(expert_name).strip()
            )
        except Expert.DoesNotExist:
            raise ValueError(f"Expert not found: {expert_name}")

    def get_textbooks(self, textbooks_raw):
        """
        Accepts comma-separated textbook names.
        """
        if not textbooks_raw:
            return []

        names = [
            name.strip()
            for name in str(textbooks_raw).split(",")
            if name.strip()
        ]

        textbooks = []
        for name in names:
            try:
                textbooks.append(
                    Textbook.objects.get(name__iexact=name)
                )
            except Textbook.DoesNotExist:
                raise ValueError(f"Textbook not found: {name}")

        return textbooks

    # ---------- API ----------

    def post(self, request, *args, **kwargs):
        excel_file = request.FILES.get("excel_file")
        if not excel_file:
            return Response(
                {"error": "excel_file is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            df = self.process_excel(excel_file)
        except Exception as e:
            return Response({"error": str(e)}, status=400)

        results = []

        for index, row in df.iterrows():
            full_name = str(row.get("full_name", "")).strip()
            role = str(row.get("role", "")).strip()

            row_data = {
                "full_name": full_name,
                "role": role,
                "username": "",
                "password": "",
                "user_id": "",
                "textbook_help_profile_id": "",
                "expert": str(row.get("expert_name", "")).strip(),
                "textbooks": str(row.get("textbooks", "")).strip(),
                "status": "failed",
                "error": "",
            }

            try:
                with transaction.atomic():
                    if not full_name:
                        raise ValueError("Empty full_name")

                    name_parts = self.clean_name_parts(full_name)
                    username = self.generate_username(name_parts)
                    password = self.generate_password(username)

                    # --- User ---
                    user = User.objects.create(
                        username=username,
                        name=full_name,
                        is_textbook_help_user=True,
                        role=role,
                    )
                    user.set_password(password)
                    user.save()

                    # --- Expert ---
                    expert = self.get_expert(row.get("expert_name"))

                    # --- TextbookHelpUser ---
                    help_profile = TextbookHelpUser.objects.create(
                        user=user,
                        school_name=str(row.get("school_name", "")).strip() or None,
                        school_branch=str(row.get("school_branch", "")).strip() or None,
                        standard=str(row.get("standard", "")).strip() or None,
                        section=str(row.get("section", "")).strip() or None,
                        address=str(row.get("address", "")).strip() or None,
                        location=str(row.get("location", "")).strip() or None,
                        expert=expert,
                    )

                    # --- Textbooks (M2M) ---
                    textbooks = self.get_textbooks(row.get("textbooks"))
                    if textbooks:
                        help_profile.textbooks.set(textbooks)

                    row_data.update(
                        {
                            "username": username,
                            "role": role,
                            "password": password,
                            "user_id": user.id,
                            "textbook_help_profile_id": help_profile.id,
                            "status": "created",
                        }
                    )

            except Exception as e:
                logger.error(
                    f"Row {index + 2} failed for {full_name}: {str(e)}",
                    exc_info=True,
                )
                row_data["error"] = str(e)

            results.append(row_data)

        # ---------- Excel response ----------

        try:
            result_df = pd.DataFrame(results)
            result_df = result_df[
                [
                    "full_name",
                    "role",
                    "username",
                    "password",
                    "user_id",
                    "textbook_help_profile_id",
                    "expert",
                    "textbooks",
                    "status",
                    "error",
                ]
            ]

            buffer = io.BytesIO()
            result_df.to_excel(buffer, index=False)
            buffer.seek(0)

            response = HttpResponse(
                buffer,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            response[
                "Content-Disposition"
            ] = 'attachment; filename="textbook_help_bulk_upload_results.xlsx"'

            return response

        except Exception:
            logger.error("Excel generation failed", exc_info=True)
            return Response(
                {"error": "Failed to generate Excel report"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


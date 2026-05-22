import os
from datetime import datetime, time

import pandas as pd
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from praccel.users.models import Subscription, UserSubscription

User = get_user_model()


class CreateUserSubscriptionView(APIView):
    """
    Upload CSV / Excel to create or update UserSubscription.

    Excel date format expected:
    - Normal Excel date (recommended)
    - OR text like: 1 Jan 26
    """

    permission_classes = [AllowAny]

    def post(self, request):
        file = request.FILES.get("file") or request.FILES.get("csv_file")
        if not file:
            return Response({"error": "No file provided."}, status=400)

        ext = os.path.splitext(file.name)[1].lower()

        try:
            if ext == ".csv":
                df = pd.read_csv(file)
            elif ext in [".xlsx", ".xls"]:
                df = pd.read_excel(file)
            else:
                return Response(
                    {"error": "Upload CSV or Excel file only."},
                    status=400,
                )
        except Exception as e:
            return Response({"error": str(e)}, status=400)

        # Required columns
        for col in ["username", "subscription plan", "status"]:
            if col not in df.columns:
                return Response(
                    {"error": f"Missing column: {col}"},
                    status=400,
                )

        # -------- helpers --------

        def parse_date(val):
            """
            Accepts:
            - Excel datetime
            - '1 Jan 26'
            """
            if pd.isna(val):
                return None

            if isinstance(val, (datetime, pd.Timestamp)):
                return val.date()

            try:
                return datetime.strptime(str(val).strip(), "%d %b %y").date()
            except ValueError:
                raise ValueError(
                    f"Invalid date '{val}'. Use Excel date or '1 Jan 26'."
                )

        def parse_time(val, is_end=False):
            if pd.isna(val):
                return time(23, 59, 1) if is_end else time(0, 0, 1)

            # Excel already parsed it
            if isinstance(val, (datetime, pd.Timestamp)):
                return val.time()

            time_str = str(val).strip()

            # Try HH:MM:SS
            try:
                return datetime.strptime(time_str, "%H:%M:%S").time()
            except ValueError:
                pass

            # Try HH:MM
            try:
                return datetime.strptime(time_str, "%H:%M").time()
            except ValueError:
                raise ValueError(
                    f"Invalid time '{val}'. Use HH:MM or HH:MM:SS."
                )

        results = []
        created = 0
        updated = 0

        with transaction.atomic():
            for idx, row in df.iterrows():
                row_no = idx + 2  # Excel row number

                try:
                    username = str(row["username"]).strip()
                    plan_name = str(row["subscription plan"]).strip()
                    status_value = str(row["status"]).lower().strip()

                    start_date = parse_date(row.get("subscription start date")) or timezone.now().date()
                    end_date = parse_date(row.get("subscription end date"))

                    start_time = parse_time(row.get("subscription start time"))
                    end_time = parse_time(row.get("subscription end time"), is_end=True)

                    start_dt = timezone.make_aware(datetime.combine(start_date, start_time))
                    end_dt = (
                        timezone.make_aware(datetime.combine(end_date, end_time))
                        if end_date
                        else None
                    )

                    user = User.objects.filter(username=username).first()
                    if not user:
                        raise ValueError(f"User '{username}' not found")

                    subscription = Subscription.objects.filter(
                        name__iexact=plan_name
                    ).first()
                    if not subscription:
                        raise ValueError(f"Plan '{plan_name}' not found")

                    active = UserSubscription.objects.filter(
                        user=user,
                        subscription=subscription,
                        status=UserSubscription.SubscriptionStatus.ACTIVE,
                        end_date__gt=timezone.now(),
                    ).first()

                    pending = UserSubscription.objects.filter(
                        user=user,
                        subscription=subscription,
                        status=UserSubscription.SubscriptionStatus.PENDING,
                    ).first()

                    if active:
                        results.append(
                            {
                                "row": row_no,
                                "status": "skipped",
                                "reason": "Active subscription exists",
                            }
                        )
                        continue

                    if pending:
                        pending.start_date = start_dt
                        pending.end_date = end_dt or (
                            start_dt
                            + timezone.timedelta(days=subscription.duration_days)
                        )
                        pending.status = (
                            status_value
                            if status_value
                            in dict(UserSubscription.SubscriptionStatus.choices)
                            else UserSubscription.SubscriptionStatus.PENDING
                        )
                        pending.save()
                        updated += 1
                        results.append(
                            {"row": row_no, "status": "updated"}
                        )
                    else:
                        UserSubscription.objects.create(
                            user=user,
                            subscription=subscription,
                            status=status_value
                            if status_value
                            in dict(UserSubscription.SubscriptionStatus.choices)
                            else UserSubscription.SubscriptionStatus.PENDING,
                            start_date=start_dt,
                            end_date=end_dt
                            or start_dt
                            + timezone.timedelta(days=subscription.duration_days),
                        )
                        created += 1
                        results.append(
                            {"row": row_no, "status": "created"}
                        )

                except Exception as e:
                    results.append(
                        {
                            "row": row_no,
                            "status": "failed",
                            "reason": str(e),
                        }
                    )

        return Response(
            {
                "summary": {
                    "created": created,
                    "updated": updated,
                    "failed": len([r for r in results if r["status"] == "failed"]),
                    "total": len(df),
                },
                "details": results,
            }
        )


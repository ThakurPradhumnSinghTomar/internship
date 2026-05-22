
from django.core.files.base import ContentFile
import uuid
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db import transaction
from django.db.models import F, Q, Sum

from praccel.users.models import CreditWallet, CreditUsage, TeacherCreditWallet, TeacherRecording


def consume_submission_credit(*, submission, teacher):
    school_branch = teacher.school_branch
    now = timezone.now()

    with transaction.atomic():

        # Prevent double charging FIRST
        if CreditUsage.objects.filter(submission=submission).exists():
            return

        wallets = (
            CreditWallet.objects
            .select_for_update()   # 🔒 lock rows
            .filter(
                school_branch=school_branch,
                is_active=True,
                valid_from__lte=now,
            )
            .filter(
                Q(valid_until__isnull=True) | Q(valid_until__gte=now)
            )
            .annotate(
                remaining=F("total_credits") - F("used_credits")
            )
            .filter(remaining__gt=0)
            .order_by(
                "valid_until",   # earliest expiry first
                "created"
            )
        )

        wallet = wallets.first()

        if not wallet:
            raise ValidationError("Credit limit exhausted for this school.")

        CreditUsage.objects.create(
            wallet=wallet,
            teacher=teacher,
            submission=submission,
            credits_used=1,
        )

        wallet.used_credits = F("used_credits") + 1
        wallet.save(update_fields=["used_credits"])


def get_available_credits(*, school_branch_id):
    now = timezone.now()

    wallets = (
        CreditWallet.objects
        .filter(
            school_branch_id=school_branch_id,
            is_active=True,
            valid_from__lte=now,
        )
        .filter(Q(valid_until__isnull=True) | Q(valid_until__gte=now))
        .annotate(remaining=F("total_credits") - F("used_credits"))
        .filter(remaining__gt=0)
    )

    aggregate = wallets.aggregate(
        total_remaining=Sum("remaining")
    )

    total_remaining = aggregate["total_remaining"] or 0

    return {
        "remaining_credits": total_remaining,
        "is_exhausted": total_remaining <= 0,
    }


# FOR NEW BASIC CLASSROOM RECORDING FEATURE .


@transaction.atomic
def create_recording_and_consume_credit(
    *,
    wallet_id: int,
    teacher,
    reading_content,
    wav_bytes: bytes,
    recording_data: dict,
    duration: float | None = None,
):
    wallet = (
        TeacherCreditWallet.objects
        .select_for_update()
        .get(id=wallet_id, is_active=True)
    )

    if wallet.remaining_credits < 1:
        raise ValidationError("Credits exhausted")

    filename = f"{uuid.uuid4()}.wav"

    recording = TeacherRecording.objects.create(
        teacher=teacher,
        wallet=wallet,
        reading_content=reading_content,
        audio_file=ContentFile(wav_bytes, name=filename),  # 🔥 uploads to S3
        duration=duration,
        **recording_data,
    )

    wallet.used_credits += 1
    wallet.save(update_fields=["used_credits"])

    return recording, wallet.remaining_credits

import os
import subprocess
from django.conf import settings
import pyloudnorm as pyln
import soundfile as sf
import tempfile


def calculate_loudness(audio_field):
    storage = audio_field.storage
    key = audio_field.name

    try:
        with storage.open(key, "rb") as f:
            with tempfile.NamedTemporaryFile(delete=True) as tmp:
                tmp.write(f.read())
                tmp.seek(0)

                # ---- SAFETY CHECKS ----
                if os.path.getsize(tmp.name) == 0:
                    raise ValueError("Downloaded file is empty")

                try:
                    data, rate = sf.read(tmp.name)
                except Exception:
                    raise ValueError("Unsupported or invalid audio format")

                meter = pyln.Meter(rate)
                loudness = meter.integrated_loudness(data)

                return float(loudness)

    except Exception as e:
        # This is critical: return error instead of crashing
        raise ValueError(f"Error reading audio: {e}")


def process_audio_loudness_and_normalize(audio_field, target_lufs):
    """
    Single pipeline:
    - download from S3 once
    - calculate loudness
    - FFmpeg normalize
    - upload normalized output
    - return before & after loudness
    """

    storage = audio_field.storage
    key = audio_field.name

    # STEP 1 — Download once into temp file
    with storage.open(key, "rb") as f_in:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_in:
            tmp_in.write(f_in.read())
            input_path = tmp_in.name

    # STEP 2 — Calculate loudness BEFORE normalization
    data, rate = sf.read(input_path)
    meter = pyln.Meter(rate)
    before_loudness = float(meter.integrated_loudness(data))

    # STEP 3 — Normalize audio → temp output
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
        output_path = tmp_out.name

    cmd = [
        "ffmpeg",
        "-i", input_path,
        "-af", f"loudnorm=I={float(target_lufs)}:TP=-1.5:LRA=11",
        "-y",
        output_path,
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    # STEP 4 — Upload normalized audio to S3 (overwrite existing)
    storage.delete(key)
    with open(output_path, "rb") as f_out:
        storage.save(key, f_out)

    # STEP 5 — Measure loudness AFTER normalization
    data_out, rate_out = sf.read(output_path)
    after_loudness = float(pyln.Meter(rate_out).integrated_loudness(data_out))

    return before_loudness, after_loudness

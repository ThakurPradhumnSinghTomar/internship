import re


def parse_azure_response(azure_response):
    if not azure_response:
        return {"transcript": "", "words": [], "error": "Empty or None response"}

    try:
        responses = azure_response if isinstance(azure_response, list) else [azure_response]

        full_transcript = []
        raw_words = []

        for segment in responses:
            if not isinstance(segment, dict):
                continue

            nbest = segment.get("NBest", [])

            if not nbest:
                text = segment.get("DisplayText", "")
                if text:
                    full_transcript.append(text)
                continue

            best = nbest[0]

            text = best.get("Display", segment.get("DisplayText", ""))
            if text:
                full_transcript.append(text)

            for w in best.get("Words", []):
                start = w["Offset"] / 10_000_000
                end = (w["Offset"] + w["Duration"]) / 10_000_000

                raw_words.append({
                    "text": w["Word"],
                    "start": round(start, 2),
                    "end": round(end, 2),
                })

        # ---- MERGE APOSTROPHE TOKENS HERE ----
        merged_words = []
        index = 0
        i = 0

        while i < len(raw_words):
            current = raw_words[i]

            if (
                i + 1 < len(raw_words)
                and raw_words[i + 1]["text"] in ("'s", "’s", "'t", "’t", "'re", "’re", "'ve", "’ve", "'ll", "’ll")
            ):
                next_word = raw_words[i + 1]

                merged_words.append({
                    "index": index,
                    "text": current["text"] + next_word["text"],
                    "start": current["start"],
                    "end": next_word["end"],
                })

                index += 1
                i += 2
            else:
                merged_words.append({
                    "index": index,
                    "text": current["text"],
                    "start": current["start"],
                    "end": current["end"],
                })

                index += 1
                i += 1

        return {
            "transcript": " ".join(full_transcript),
            "words": merged_words,
        }

    except Exception as e:
        return {
            "transcript": "",
            "words": [],
            "error": str(e),
        }


def count_words_from_content(text: str) -> int:
    if not text:
        return 0
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    return len(text.split())


def count_words_from_timed_transcript(timed_transcript: list) -> int:
    parsed = parse_azure_response(timed_transcript)
    if not parsed or "words" not in parsed:
        return 0
    return len(parsed["words"])

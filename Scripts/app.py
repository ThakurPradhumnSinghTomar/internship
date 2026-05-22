import logging
import os
import re
from urllib.parse import urlparse

import psycopg2
from psycopg2.extras import RealDictCursor

# === LOGGING SETUP ===
LOG_FILE = "upsert_log.txt"
logging.basicConfig(
    filename=LOG_FILE,
    filemode="w",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger()

# === CONFIGURATION ===
DATABASE_URL = "postgres://praccel:Praccel_2022@praccel.cpmhbbnhdzgw.ap-south-1.rds.amazonaws.com:5432/praccel"
DUMP_FILE_PATH = "expert_audio_tables.sql"


def parse_db_url(url):
    result = urlparse(url)
    return {
        "dbname": result.path[1:],
        "user": result.username,
        "password": result.password,
        "host": result.hostname,
        "port": result.port or 5432,
    }


DB_CONFIG = parse_db_url(DATABASE_URL)

# === UTILS ===
def parse_insert_statements(sql):
    return [
        stmt.strip()
        for stmt in sql.split(";")
        if stmt.strip().lower().startswith("insert")
    ]


def extract_values(stmt):
    pattern = r"VALUES\s*\((.*)\)\s*$"
    match = re.search(pattern, stmt, re.IGNORECASE | re.DOTALL)
    if match:
        values = []
        current = ""
        in_quotes = False
        for char in match.group(1):
            if char == "'" and (len(current) == 0 or current[-1] != "\\"):
                in_quotes = not in_quotes
            if char == "," and not in_quotes:
                values.append(current.strip())
                current = ""
            else:
                current += char
        if current:
            values.append(current.strip())
        return [val.strip("'") for val in values]
    return []


def clean_string(val):
    return val.strip().strip("'").replace("\\'", "'")


# === CORE ===
def upsert_data():
    with open(DUMP_FILE_PATH, encoding="utf-8") as f:
        raw_sql = f.read()

    statements = parse_insert_statements(raw_sql)
    logger.info(f"📂 Reading SQL from: {DUMP_FILE_PATH}")
    logger.info(f"🔍 Found {len(statements)} raw INSERT statements.")

    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        for i, stmt in enumerate(statements, 1):
            try:
                if "assignment_readingcontent " in stmt:
                    values = extract_values(stmt)
                    reading_content_id = int(values[0])
                    content = clean_string(values[3])

                    cur.execute(
                        "SELECT content FROM public.assignment_readingcontent WHERE id = %s",
                        (reading_content_id,),
                    )
                    row = cur.fetchone()
                    if row:
                        if len(content) > len(row["content"]):
                            logger.info(
                                f"⚡ Updating content for ReadingContent ID {reading_content_id}"
                            )
                            cur.execute(
                                "UPDATE public.assignment_readingcontent SET content = %s WHERE id = %s",
                                (content, reading_content_id),
                            )
                            logger.info("✅ Content updated")
                        else:
                            logger.info(
                                "⚠️  Skipped update: new content is not longer."
                            )
                    else:
                        cur.execute(stmt)
                        logger.info("✅ Inserted new reading content")
                    conn.commit()

                elif "assignment_readingcontentaudios " in stmt:
                    values = extract_values(stmt)
                    reading_content_id = int(values[5])
                    expert_id = int(values[6])
                    file_path = clean_string(values[3])

                    cur.execute(
                        "SELECT id, expert_audio FROM public.assignment_readingcontentaudios WHERE reading_content_id = %s AND expert_id = %s",
                        (reading_content_id, expert_id),
                    )
                    row = cur.fetchone()
                    if row:
                        if row["expert_audio"] != file_path:
                            cur.execute(
                                "UPDATE public.assignment_readingcontentaudios SET expert_audio = %s WHERE id = %s",
                                (file_path, row["id"]),
                            )
                            logger.info("✅ Updated expert audio path")
                        else:
                            logger.info(
                                f"⚠️  Skipped duplicate entry in statement #{i}"
                            )
                    else:
                        try:
                            cur.execute(stmt)
                            logger.info("✅ Inserted reading content audio")
                        except psycopg2.errors.UniqueViolation:
                            logger.info(
                                f"⚠️  Unique constraint hit for ReadingContentAudio (reading_content_id={reading_content_id}, expert_id={expert_id})"
                            )
                            conn.rollback()
                        else:
                            conn.commit()

                elif "assignment_wordcontentaudios " in stmt:
                    values = extract_values(stmt)
                    if len(values) < 7:
                        logger.error(
                            f"❌ Skipping statement #{i}: Not enough values (got {len(values)}), expected at least 7."
                        )
                        continue
                    word_content_id = int(values[5])
                    expert_id = int(values[6])
                    file_path = clean_string(values[3])

                    cur.execute(
                        "SELECT id, expert_audio FROM public.assignment_wordcontentaudios WHERE word_content_id = %s AND expert_id = %s",
                        (word_content_id, expert_id),
                    )
                    row = cur.fetchone()
                    if row:
                        if row["expert_audio"] != file_path:
                            cur.execute(
                                "UPDATE public.assignment_wordcontentaudios SET expert_audio = %s WHERE id = %s",
                                (file_path, row["id"]),
                            )
                            logger.info("✅ Updated expert audio path for WordContent")
                            conn.commit()
                        else:
                            logger.info(
                                f"⚠️  Skipped duplicate entry in statement #{i}"
                            )
                    else:
                        try:
                            cur.execute(stmt)
                            logger.info("✅ Inserted word content audio")
                            conn.commit()
                        except psycopg2.errors.UniqueViolation:
                            conn.rollback()
                            logger.info(
                                f"⚠️  Unique constraint hit for WordContentAudio (word_content_id={word_content_id}, expert_id={expert_id})"
                            )
                        except Exception as e:
                            conn.rollback()
                            logger.error(f"❌ Failed to insert wordcontentaudio: {e}")

                elif "assignment_expert " in stmt:
                    values = extract_values(stmt)
                    expert_name = clean_string(values[1])
                    expert_details = clean_string(values[2]) if len(values) > 2 else ""

                    cur.execute(
                        "SELECT id FROM public.assignment_expert WHERE expert_name = %s",
                        (expert_name,),
                    )
                    row = cur.fetchone()
                    if not row:
                        cur.execute(
                            "INSERT INTO public.assignment_expert (expert_name, expert_details) VALUES (%s, %s)",
                            (expert_name, expert_details),
                        )
                        logger.info(f"✅ Inserted new expert: {expert_name}")
                        conn.commit()
                    else:
                        logger.info(f"⚠️  Skipped existing expert: {expert_name}")

                elif "assignment_wordcontent " in stmt:
                    values = extract_values(stmt)
                    word = clean_string(values[1])
                    pos = clean_string(values[2])
                    pronunciation = clean_string(values[3])
                    standard = clean_string(values[4])

                    cur.execute(
                        "SELECT id FROM public.assignment_wordcontent WHERE word = %s AND part_of_speech = %s",
                        (word, pos),
                    )
                    row = cur.fetchone()
                    if not row:
                        cur.execute(
                            "INSERT INTO public.assignment_wordcontent (word, part_of_speech, pronunciation, standard) VALUES (%s, %s, %s, %s)",
                            (word, pos, pronunciation, standard),
                        )
                        logger.info(f"✅ Inserted WordContent: {word}")
                        conn.commit()
                    else:
                        logger.info(f"⚠️  WordContent already exists: {word} - {pos}")

                elif "assignment_readingcontentimages " in stmt:
                    values = extract_values(stmt)
                    reading_content_id = int(values[1])
                    word_index = int(values[2])
                    high_res = clean_string(values[3])
                    medium_res = clean_string(values[4]) if len(values) > 4 else ""
                    low_res = clean_string(values[5]) if len(values) > 5 else ""

                    cur.execute(
                        "SELECT id FROM public.assignment_readingcontentimages WHERE reading_content_id = %s AND word_index = %s",
                        (reading_content_id, word_index),
                    )
                    row = cur.fetchone()
                    if not row:
                        cur.execute(
                            "INSERT INTO public.assignment_readingcontentimages (reading_content_id, word_index, high_resolution, medium_resolution, low_resolution) VALUES (%s, %s, %s, %s, %s)",
                            (
                                reading_content_id,
                                word_index,
                                high_res,
                                medium_res,
                                low_res,
                            ),
                        )
                        logger.info(
                            f"✅ Inserted ReadingContentImage at index {word_index}"
                        )
                        conn.commit()
                    else:
                        logger.info(f"⚠️  Image already exists at index {word_index}")
            except Exception as e:
                conn.rollback()
                logger.error(f"❌ Error processing statement #{i}: {e}")

    finally:
        cur.close()
        conn.close()

    logger.info("\n🎉 All statements processed successfully.")
    logger.info("🔒 Connection closed.")


# === MAIN ===
if __name__ == "__main__":
    upsert_data()

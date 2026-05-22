import json
import logging
import os
import sys
import traceback
import uuid
from collections import OrderedDict
from datetime import datetime
from io import BytesIO
from json import JSONDecodeError

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.db import models

from praccel.assignment.utils import (
    convert_mka_bytes_to_wav,
    get_mistake_word_indexes,
    speech_to_text,
)


class ErrorLogger:
    """
    A utility class to handle comprehensive error logging to a single file
    with flexible path handling
    """

    _instance = None
    _logger = None

    def __new__(cls):
        if not cls._instance:
            cls._instance = super().__new__(cls)
            cls._setup_logger()
        return cls._instance

    @classmethod
    def _setup_logger(cls):
        """
        Setup a single logger that writes to a consistent file
        with robust path handling
        """
        # Attempt to get BASE_DIR from Django settings
        try:
            from django.conf import settings

            base_dir = getattr(settings, "BASE_DIR", None)
        except (ImportError, AttributeError):
            base_dir = None

        # Fallback path handling
        if not base_dir:
            # Use the project root (assuming this file is in a subdirectory)
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

        # Create logs directory
        log_dir = os.path.join(base_dir, "error_logs")
        os.makedirs(log_dir, exist_ok=True)

        # Single log file for all errors
        log_filename = os.path.join(log_dir, "audio_errors.log")

        # Configure logging
        cls._logger = logging.getLogger("audio_error_logger")
        cls._logger.setLevel(logging.ERROR)

        # Create file handler if not already exists
        if not cls._logger.handlers:
            try:
                file_handler = logging.FileHandler(log_filename)
                file_handler.setLevel(logging.ERROR)

                # Create a formatter that includes timestamp
                formatter = logging.Formatter(
                    "%(asctime)s - %(levelname)s - %(message)s"
                )
                file_handler.setFormatter(formatter)

                cls._logger.addHandler(file_handler)
            except PermissionError:
                print(
                    f"WARNING: Unable to create log file at {log_filename}. "
                    "Check file permissions."
                )
            except Exception as e:
                print(f"ERROR setting up logger: {e}")

    def log_error(
        self, error, user_uuid=None, original_text=None, user_text=None, error_type=None
    ):
        """
        Log errors to a single file with comprehensive details

        Args:
            error (Exception): The error that occurred
            user_uuid (str, optional): UUID of the user
            original_text (str, optional): Original text before error
            user_text (str, optional): User-provided text
            error_type (str, optional): Type of error
        """
        # Prepare error details
        error_details = {
            "timestamp": datetime.now().isoformat(),
            "user_uuid": str(user_uuid) if user_uuid else None,
            "error_type": error_type or type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "original_text": str(original_text)[:500] if original_text else None,
            "user_text": str(user_text)[:500] if user_text else None,
        }

        try:
            self._logger.error(json.dumps(error_details, indent=2))
        except Exception as log_error:
            # Fallback error logging if primary method fails
            print(f"Error logging failed: {log_error}")
            print(json.dumps(error_details, indent=2))

        return error_details


class TrialAudioConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.audio_data = None
        self.recording_limit_per_content = 2
        self.user_uuid = None
        self.trial_user = None
        self.error_logger = ErrorLogger()

    async def connect(self):
        await self.accept()

        # Check if the frontend provided a UUID in the query parameters
        query_string = self.scope.get("query_string", b"").decode()
        query_params = {}

        # Parse query parameters
        if query_string:
            for param in query_string.split("&"):
                if "=" in param:
                    key, value = param.split("=", 1)
                    query_params[key] = value

        provided_uuid = query_params.get("user_uuid")

        if provided_uuid:
            try:
                # Validate the provided UUID
                self.user_uuid = str(uuid.UUID(provided_uuid))

                # Check if this user exists in the database, create if not
                from praccel.assignment.models import TrialRecordings

                existing_user = await sync_to_async(
                    lambda: TrialRecordings.objects.filter(
                        uuid=uuid.UUID(self.user_uuid)
                    ).first()
                )()
                if existing_user:
                    self.trial_user = existing_user
                else:
                    self.trial_user = await sync_to_async(
                        TrialRecordings.objects.create(uuid=uuid.UUID(self.user_uuid))
                    )()
                # Get or create the trial user
                # self.trial_user, created = await sync_to_async(
                #     lambda: TrialRecordings.objects.get_or_create(
                #         uuid=uuid.UUID(self.user_uuid)
                #     )
                # )()

                # Inform the client we're using their provided UUID
                await self.send(
                    text_data=json.dumps(
                        {
                            "type": "connection_established",
                            "user_uuid": self.user_uuid,
                            "message": "Connected to audio service using provided UUID.",
                        }
                    )
                )
            except ValueError:
                # Invalid UUID format, generate a new one
                self.user_uuid = str(uuid.uuid4())
                await self.send(
                    text_data=json.dumps(
                        {
                            "type": "connection_established",
                            "user_uuid": self.user_uuid,
                            "message": "Invalid UUID format provided. Generated new UUID.",
                        }
                    )
                )
        else:
            # No UUID provided, generate a new one
            self.user_uuid = str(uuid.uuid4())
            await self.send(
                text_data=json.dumps(
                    {
                        "type": "connection_established",
                        "user_uuid": self.user_uuid,
                        "message": "Connected to audio service. Store this UUID for future sessions.",
                    }
                )
            )

    async def disconnect(self, close_code=None):
        print(f"WebSocket disconnected with code: {close_code}")
        self.audio_data = None
        await self.close()

    async def receive(self, text_data=None, bytes_data=None):
        try:
            data = {}
            if text_data:
                try:
                    data = json.loads(text_data)
                    print(f"Received text data: {data}")
                except JSONDecodeError as err:
                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": f"JSON decode error: {err.msg}",
                                "user_uuid": self.user_uuid,
                            }
                        )
                    )
                    return

            # UUID check is now handled in connect method, so we can remove that code from here
            # Instead, we might want to confirm the UUID in requests matches what we have
            request_uuid = data.get("user_uuid")
            if request_uuid and request_uuid != self.user_uuid:
                await self.send(
                    text_data=json.dumps(
                        {
                            "error": "UUID mismatch. Use the UUID provided during connection.",
                            "user_uuid": self.user_uuid,
                        }
                    )
                )
                return

            if data.get("type") == "start_recording":
                print("Starting new recording")
                # Initialize the audio data buffer
                self.audio_data = bytearray()

                reading_content_id = data.get("reading_content_id")
                if not reading_content_id:
                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": "Reading content ID is required",
                                "user_uuid": self.user_uuid,
                            }
                        )
                    )
                    return

                # Check per-content recording limits
                from praccel.assignment.models import TrialRecordings

                content_recording_count = await sync_to_async(
                    lambda: TrialRecordings.objects.filter(
                        uuid=uuid.UUID(self.user_uuid),
                        reading_content_id=reading_content_id,
                    ).count()
                )()

                print(
                    f"Current recording count for content {reading_content_id}: {content_recording_count}"
                )

                if content_recording_count >= self.recording_limit_per_content:
                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": f"Trial recording limit reached ({self.recording_limit_per_content}) for this content. Please upgrade for unlimited recordings.",
                                "user_uuid": self.user_uuid,
                                "reading_content_id": reading_content_id,
                                "content_info": {
                                    "recordings_used": content_recording_count,
                                    "recordings_limit": self.recording_limit_per_content,
                                    "recordings_remaining": 0,
                                    "limit_reached": True,
                                },
                            }
                        )
                    )
                    return

                print(f"Audio buffer initialized, size: {len(self.audio_data)}")

                # Send back content-specific recording info
                await self.send(
                    text_data=json.dumps(
                        {
                            "type": "recording_started",
                            "user_uuid": self.user_uuid,
                            "reading_content_id": reading_content_id,
                            "content_info": {
                                "recordings_used": content_recording_count,
                                "recordings_limit": self.recording_limit_per_content,
                                "recordings_remaining": self.recording_limit_per_content
                                - content_recording_count,
                                "limit_reached": False,
                            },
                        }
                    )
                )

            elif data.get("type") == "stop_recording":
                print("Stop recording received")
                reading_content_id = data.get("reading_content_id")
                if not reading_content_id:
                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": "Reading content ID is required",
                                "user_uuid": self.user_uuid,
                            }
                        )
                    )
                    return

                if not hasattr(self, "audio_data") or self.audio_data is None:
                    print("No audio data found")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": "Empty recording detected - no audio data",
                                "user_uuid": self.user_uuid,
                            }
                        )
                    )
                    return

                try:
                    # First check if we received bytes in this message and add them
                    if bytes_data:
                        print(
                            f"Received final audio chunk of size: {len(bytes_data)} bytes"
                        )
                        self.audio_data += bytes_data

                    # Now convert the complete audio data to bytes
                    try:
                        print("Converting audio data to WAV")
                        audio_bytes = bytes(self.audio_data)
                        if len(audio_bytes) < 100:  # Add a minimum size check
                            raise ValueError(
                                f"Audio data too small: {len(audio_bytes)} bytes"
                            )

                        wav_data = convert_mka_bytes_to_wav(audio_bytes)

                        if not wav_data or len(wav_data) == 0:
                            raise ValueError("WAV conversion returned empty data")

                        print(
                            f"WAV conversion successful, result size: {len(wav_data)} bytes"
                        )

                    except Exception as conv_error:
                        print(f"Audio conversion error: {str(conv_error)}")
                        error_details = self.error_logger.log_error(
                            conv_error,
                            user_uuid=self.user_uuid,
                            original_text=reading_content.content,
                            # user_text=transcribed_text,
                            error_type="Audio conversion failed",
                        )
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "error": f"Audio conversion failed: {str(conv_error)}",
                                    "user_uuid": self.user_uuid,
                                }
                            )
                        )
                        # Important: Reset the audio buffer even after failed conversion
                        self.audio_data = None
                        return

                    # Get reading content for comparison
                    print(f"Fetching reading content with ID: {reading_content_id}")
                    from praccel.assignment.models import ReadingContent

                    reading_content = await sync_to_async(ReadingContent.objects.get)(
                        id=reading_content_id
                    )

                    # Perform speech-to-text
                    print(
                        f"Performing speech-to-text with locale: {reading_content.locale_language}"
                    )
                    azure_response = speech_to_text(
                        wav_data, reading_content.locale_language
                    )
                    # transcribed_text = azure_response.get("DisplayText", "").strip()
                    best_match = azure_response["NBest"][
                        0
                    ]  # Most confident transcription
                    transcribed_text = best_match.get("Display", "").strip()

                    print(f"Transcribed text: '{transcribed_text}'")

                    if not transcribed_text:
                        print("No speech detected in recording")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "error": "No speech detected in recording",
                                    "user_uuid": self.user_uuid,
                                }
                            )
                        )
                        return

                    # Calculate mistakes and score
                    # print("Calculating mistakes")
                    misspelled_word_indexes = get_mistake_word_indexes(
                        transcribed_text, reading_content.content
                    )
                    # print(f"Misspelled word indexes: {misspelled_word_indexes}")

                    # Safety check for empty content or transcription
                    if not reading_content.content:
                        # print("Reading content is empty")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "error": "Reading content is empty",
                                    "user_uuid": self.user_uuid,
                                }
                            )
                        )
                        return

                    content_words = reading_content.content.split()
                    total_words = len(content_words)
                    print(f"Total words in content: {total_words}")

                    if total_words == 0:
                        print("Reading content has no words")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "error": "Reading content has no words",
                                    "user_uuid": self.user_uuid,
                                }
                            )
                        )
                        return

                    correct_words = total_words - len(misspelled_word_indexes)
                    score = round((correct_words / total_words) * 100, 2)
                    print(
                        f"Score calculated: {score}% ({correct_words}/{total_words} correct)"
                    )

                    # Create recording entry using UUID object consistently
                    print(f"Creating trial recording with UUID: {self.user_uuid}")
                    from praccel.assignment.models import TrialRecordings

                    trial_recording = await sync_to_async(
                        TrialRecordings.objects.create
                    )(
                        uuid=uuid.UUID(self.user_uuid),
                        score=score,
                        transcribed_text=transcribed_text,
                        reading_content=reading_content,
                    )
                    print(f"Created trial recording with ID: {trial_recording.id}")

                    # Get the updated content-specific recording count
                    content_recording_count = await sync_to_async(
                        lambda: TrialRecordings.objects.filter(
                            uuid=uuid.UUID(self.user_uuid),
                            reading_content_id=reading_content_id,
                        ).count()
                    )()
                    print(f"Updated recording count: {content_recording_count}")

                    remaining = max(
                        0, self.recording_limit_per_content - content_recording_count
                    )
                    limit_reached = (
                        content_recording_count >= self.recording_limit_per_content
                    )

                    # Get the actual misspelled words
                    misspelled_words_list = []

                    # Only process misspelled words if there are any
                    if misspelled_word_indexes:
                        print(
                            f"Processing {len(misspelled_word_indexes)} misspelled words"
                        )
                        from praccel.assignment.models import ReadingContentWordsMapping

                        misspelled_words_queryset = await sync_to_async(list)(
                            ReadingContentWordsMapping.objects.filter(
                                reading_content_id=reading_content_id,
                                index__in=misspelled_word_indexes,
                            )
                        )

                        from praccel.assignment.models import WordContentAudios

                        for word_mapping in misspelled_words_queryset:
                            try:
                                word = await sync_to_async(
                                    lambda wm: wm.word_content.word
                                )(word_mapping)
                                await sync_to_async(
                                    trial_recording.misspelled_word_mappings.add
                                )(word_mapping)
                                print(
                                    f"Added misspelled word: {word} at index {word_mapping.index}"
                                )

                                # Get the default audio for this word_content
                                default_audio = await sync_to_async(
                                    lambda wm: WordContentAudios.objects.filter(
                                        word_content=wm.word_content, default=True
                                    ).first()
                                )(word_mapping)

                                audio_url = None
                                expert_name = None
                                if default_audio:
                                    audio_url = await sync_to_async(
                                        lambda a: a.expert_audio.url
                                        if a.expert_audio
                                        else None
                                    )(default_audio)
                                    expert_name = await sync_to_async(
                                        lambda a: a.expert.expert_name
                                        if a.expert
                                        else None
                                    )(default_audio)

                                misspelled_words_list.append(
                                    {
                                        "index": word_mapping.index,
                                        "word": word,
                                        "audio_url": audio_url,
                                        "expert_name": expert_name,
                                    }
                                )
                            except Exception as word_error:
                                # Log error but continue processing other words
                                self.error_logger.log_error(
                                    e,
                                    user_uuid=self.user_uuid,
                                    original_text=reading_content.content,
                                    user_text=transcribed_text,
                                    error_type="Error processing misspelled word",
                                )
                                print(f"Error processing misspelled word: {word_error}")
                                continue

                    response = {
                        "detail": "Analysis Complete",
                        "user_uuid": self.user_uuid,
                        "reading_content_id": reading_content_id,
                        "score": score,
                        "total_words": total_words,
                        "correct_words": correct_words,
                        "misspelled_words": misspelled_words_list,
                        "transcribed_text": transcribed_text,
                        "azure_response": azure_response,
                        "content_info": {
                            "recordings_used": content_recording_count,
                            "recordings_limit": self.recording_limit_per_content,
                            "recordings_remaining": remaining,
                            "limit_reached": limit_reached,
                        },
                    }

                    # Clear the audio data
                    self.audio_data = None
                    print("Audio data buffer cleared")

                    # Send the response
                    print("Sending analysis results")
                    await self.send(text_data=json.dumps(response))

                except Exception as e:
                    error_details = self.error_logger.log_error(
                        e,
                        user_uuid=self.user_uuid,
                        original_text=reading_content.content,
                        user_text=transcribed_text,
                        error_type="Error processing audio",
                    )

                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": f"Error processing audio: {str(e)}",
                                "error details": error_details,
                                "user_uuid": self.user_uuid,
                            }
                        )
                    )

            elif data.get("type") == "content_info_request":
                reading_content_id = data.get("reading_content_id")
                if not reading_content_id:
                    await self.send(
                        text_data=json.dumps(
                            {
                                "error": "Reading content ID is required",
                                "user_uuid": self.user_uuid,
                            }
                        )
                    )
                    return

                # Get content-specific recording count
                from praccel.assignment.models import TrialRecordings

                content_recording_count = await sync_to_async(
                    lambda: TrialRecordings.objects.filter(
                        uuid=uuid.UUID(self.user_uuid),
                        reading_content_id=reading_content_id,
                    ).count()
                )()

                remaining = max(
                    0, self.recording_limit_per_content - content_recording_count
                )
                limit_reached = (
                    content_recording_count >= self.recording_limit_per_content
                )

                await self.send(
                    text_data=json.dumps(
                        {
                            "type": "content_info",
                            "user_uuid": self.user_uuid,
                            "reading_content_id": reading_content_id,
                            "content_info": {
                                "recordings_used": content_recording_count,
                                "recordings_limit": self.recording_limit_per_content,
                                "recordings_remaining": remaining,
                                "limit_reached": limit_reached,
                            },
                        }
                    )
                )

            elif data.get("type") == "word_audio_request":
                await self.handle_word_audio_request(data)

            else:
                # Handle binary audio data
                if bytes_data:
                    if not hasattr(self, "audio_data") or self.audio_data is None:
                        print("Initializing audio buffer for incoming data")
                        self.audio_data = bytearray()

                    self.audio_data += bytes_data
                    print(
                        f"Added {len(bytes_data)} bytes to audio buffer. Total size: {len(self.audio_data)}"
                    )

        except Exception as e:
            original_text = ""
            reading_content = None  # Explicitly initialize reading_content
            transcribed_text = ""  # Also initialize transcribed_text

            # Try to get original_text if possible
            try:
                if "reading_content" in locals():
                    original_text = (
                        reading_content.content
                        if reading_content and hasattr(reading_content, "content")
                        else ""
                    )
            except Exception:
                pass  # Fallback to empty string if anything goes wrong

            except Exception as conv_error:
                error_details = self.error_logger.log_error(
                    conv_error,  # Use the actual caught exception
                    user_uuid=self.user_uuid,
                    original_text="",  # Provide a default empty string
                    user_text="",
                    error_type="Audio conversion failed",
                )

                await self.send(
                    text_data=json.dumps(
                        {
                            "error": f"Unexpected error: {str(e)}",
                            "error details": conv_error,
                            "user_uuid": self.user_uuid,
                        }
                    )
                )
                self.audio_data = None
                return

    async def send_error_message(self, message):
        """Helper method to send an error message in JSON format."""
        await self.send(
            text_data=json.dumps(
                {
                    "detail": "Something Went Wrong",
                    "error": message,
                    "user_uuid": self.user_uuid,
                }
            )
        )

    async def handle_word_audio_request(self, data):
        try:
            # Get parameters from the request data
            reading_content_id = data.get("reading_content_id")
            if not reading_content_id:
                await self.send_error_message("Reading content ID is required")
                return

            index = data.get("index")
            if index is None:
                await self.send_error_message("Word index is required")
                return

            try:
                index = int(index)
            except (ValueError, TypeError):
                await self.send_error_message(f"Invalid index value: {index}")
                return

            from praccel.assignment.models import (
                ReadingContent,
                ReadingContentWordsMapping,
                WordContentAudios,
            )

            # Check if reading content exists
            reading_content = await sync_to_async(
                lambda: ReadingContent.objects.filter(id=reading_content_id).first()
            )()

            if not reading_content:
                await self.send_error_message(
                    f"Reading content not found: {reading_content_id}"
                )
                return

            # Check if word mapping exists
            word_mapping = await sync_to_async(
                lambda: ReadingContentWordsMapping.objects.filter(
                    reading_content=reading_content, index=index
                ).first()
            )()

            if not word_mapping:
                await self.send_error_message(
                    f"Word mapping not found for index {index}"
                )
                return

            # Get default audio for the word
            default_audio = await sync_to_async(
                lambda: WordContentAudios.objects.filter(
                    word_content=word_mapping.word_content, default=True
                ).first()
            )()

            if default_audio:
                try:
                    from praccel.assignment.api.serializers import (
                        WordContentAudioSerializer,
                    )

                    # Get the serialized data including the expert_audio path
                    serializer_data = await sync_to_async(
                        lambda: WordContentAudioSerializer(default_audio).data
                    )()

                    # Include both the audio URL and the file path
                    response = {
                        "type": "word_audio",
                        "audio": serializer_data.get("expert_audio"),
                        "audio_url": await sync_to_async(
                            lambda: default_audio.expert_audio.url
                            if default_audio.expert_audio
                            else None
                        )(),
                        "word": await sync_to_async(
                            lambda: word_mapping.word_content.word
                        )(),
                        "is_default": default_audio.default,
                        "expert_name": await sync_to_async(
                            lambda: default_audio.expert.expert_name
                            if default_audio.expert
                            else None
                        )(),
                    }

                    await self.send(text_data=json.dumps(response))
                    return
                except Exception as audio_error:
                    self.error_logger.log_error(
                        e,
                        user_uuid=self.user_uuid,
                        original_text=reading_content.content,
                        # user_text=transcribed_text,
                        error_type="Error retrieving audio data",
                    )
                    await self.send_error_message(
                        f"Error retrieving audio data: {str(audio_error)}"
                    )
                    return

            await self.send_error_message("Audio not found for this word")
        except Exception as e:
            import traceback

            print(f"Error in handle_word_audio_request: {str(e)}")
            print(traceback.format_exc())
            self.error_logger.log_error(
                e,
                user_uuid=self.user_uuid,
                original_text=reading_content.content,
                # user_text=transcribed_text,
                error_type="Error processing word audio request",
            )
            await self.send_error_message(
                f"Error processing word audio request: {str(e)}"
            )

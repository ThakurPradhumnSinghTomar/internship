import json
import logging
from json import JSONDecodeError

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.exceptions import ValidationError

from praccel.assignment.utils import (
    convert_mka_bytes_to_wav,
    get_mistake_word_indexes,
    speech_to_text_rest,
)

# Configure logging for debugging
logger = logging.getLogger(__name__)


class TeacherPracticeAudioConsumer(AsyncJsonWebsocketConsumer):
    """
    Teacher practice consumer with persisted recordings.
    One TeacherRecording = one credit usage.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.audio_data = None
        self.recording_started = False
        self.is_processing = False

        self.teacher = None
        self.wallet = None

    # -------------------- CONNECTION --------------------

    async def connect(self):
        await self.accept()

    async def disconnect(self, close_code):
        self.reset_state()
        await self.close()

    # -------------------- RECEIVE --------------------

    async def receive(self, text_data=None, bytes_data=None):
        try:
            if text_data:
                try:
                    data = json.loads(text_data)
                except JSONDecodeError:
                    await self.send_json({"detail": "Invalid JSON"})
                    return

                msg_type = data.get("type")

                if msg_type == "start_recording":
                    await self.start_recording(data)
                    return

                if msg_type == "stop_recording":
                    await self.stop_recording(data)
                    return

                if msg_type == "word_audio_request":
                    await self.handle_word_audio_request(data)
                    return

            if bytes_data and self.recording_started:
                if self.audio_data is None:
                    self.audio_data = bytearray()
                self.audio_data += bytes_data

        except Exception as e:
            await self.send_json({
                "detail": "Unexpected server error",
                "error": str(e),
            })
            self.reset_state()

    # -------------------- START RECORDING --------------------

    async def start_recording(self, data):
        from django.contrib.auth import get_user_model
        from praccel.users.models import Teacher, TeacherCreditWallet

        User = get_user_model()

        user_id = data.get("user_id")
        wallet_id = data.get("wallet_id")

        if not user_id or not wallet_id:
            await self.send_json({
                "detail": "user_id and wallet_id are required"
            })
            return

        try:
            user = await sync_to_async(User.objects.get)(id=user_id)
            teacher = await sync_to_async(Teacher.objects.get)(user=user)

            wallet = await sync_to_async(
                TeacherCreditWallet.objects.get
            )(
                id=wallet_id,
                teacher=teacher,
                is_active=True,
            )

        except User.DoesNotExist:
            await self.send_json({"detail": "Invalid user_id"})
            return

        except Teacher.DoesNotExist:
            await self.send_json({"detail": "User is not a teacher"})
            return

        except TeacherCreditWallet.DoesNotExist:
            await self.send_json({
                "detail": "Invalid or inactive wallet for this teacher"
            })
            return

        if wallet.remaining_credits <= 0:
            await self.send_json({
                "type": "credit_exhausted",
                "remaining_credits": 0,
            })
            return

        self.teacher = teacher
        self.wallet = wallet

        self.audio_data = bytearray()
        self.recording_started = True
        self.is_processing = False

        await self.send_json({
            "type": "recording_started",
            "wallet_id": wallet.id,
            "remaining_credits": wallet.remaining_credits,
        })

    # -------------------- STOP RECORDING --------------------

    async def stop_recording(self, data):
        from praccel.assignment.models import ReadingContent
        from praccel.classroom.credits.services import (
            create_recording_and_consume_credit
        )

        if self.is_processing or not self.recording_started:
            return

        self.is_processing = True
        self.recording_started = False

        if not self.audio_data:
            await self.send_json({
                "detail": "No audio recorded",
                "credit_used": False,
            })
            self.reset_state()
            return

        reading_content_id = data.get("reading_content_id")
        if not reading_content_id:
            await self.send_json({
                "detail": "reading_content_id is required",
                "credit_used": False,
            })
            self.reset_state()
            return

        try:
            wav_data = convert_mka_bytes_to_wav(bytes(self.audio_data))
            duration = None  # safe default

            try:
                # Use filter().first() pattern for safer lookup
                reading_content = await sync_to_async(
                    ReadingContent.objects.filter(id=reading_content_id).first
                )()
                
                if not reading_content:
                    logger.error(f"[TEACHER_STOP_RECORDING] ReadingContent not found for ID: {reading_content_id}")
                    await self.send_json({
                        "detail": f"Reading content with ID {reading_content_id} not found. Please verify the content ID.",
                        "error": "ReadingContent not found",
                        "credit_used": False,
                    })
                    self.reset_state()
                    return
                
            except Exception as reading_lookup_error:
                logger.exception(f"[TEACHER_STOP_RECORDING] Error fetching ReadingContent ID {reading_content_id}: {str(reading_lookup_error)}")
                await self.send_json({
                    "detail": "Error retrieving reading content. Please try again.",
                    "error": f"ReadingContent lookup error: {str(reading_lookup_error)}",
                    "credit_used": False,
                })
                self.reset_state()
                return

            azure_response = await speech_to_text_rest(
                wav_data,
                reading_content.locale_language,
            )

            if not azure_response or not azure_response.get("NBest"):
                await self.send_json({
                    "detail": "Speech not detected",
                    "credit_used": False,
                })
                return

            best_match = azure_response["NBest"][0]
            transcribed_text = best_match.get("Display", "").strip()

            if not transcribed_text:
                await self.send_json({
                    "detail": "No clear speech detected",
                    "credit_used": False,
                })
                return

            original_content = reading_content.content
            total_words = await sync_to_async(
                lambda: reading_content.words.count()
            )()

            mistake_indexes = get_mistake_word_indexes(
                transcribed_text,
                original_content,
            )

            correct_words = total_words - len(mistake_indexes)
            score = round(
                (correct_words / total_words) * 100, 2
            ) if total_words else 0

            if score <= 0:
                await self.send_json({
                    "detail": "Unclear reading, try again",
                    "score": score,
                    "mistakes": mistake_indexes,
                    "credit_used": False,
                })
                return

            recording, remaining_credits = await sync_to_async(
                create_recording_and_consume_credit,
                thread_sensitive=True,
            )(
                wallet_id=self.wallet.id,
                teacher=self.teacher,
                reading_content=reading_content,
                wav_bytes=wav_data,
                duration=duration,
                recording_data={
                    "score": score,
                    "mistakes": mistake_indexes,
                    "stt_response": azure_response,
                },
            )

            await self.send_json({
                "detail": "Reading evaluated successfully",
                "score": score,
                "mistakes": mistake_indexes,
                "credit_used": True,
                "recording_id": recording.id,
                "audio_url": recording.audio_file.url,
                "duration": recording.duration,
                "remaining_credits": remaining_credits,
            })

        except ValidationError:
            await self.send_json({
                "detail": "Credits exhausted",
                "credit_used": False,
            })

        except ReadingContent.DoesNotExist:
            await self.send_json({
                "detail": "Invalid reading_content_id",
                "credit_used": False,
            })

        except Exception as e:
            await self.send_json({
                "detail": "Audio processing failed",
                "error": str(e),
                "credit_used": False,
            })

        finally:
            self.reset_state()

    # -------------------- HELPERS --------------------

    def reset_state(self):
        self.audio_data = None
        self.recording_started = False
        self.is_processing = False
        self.teacher = None
        self.wallet = None

    async def handle_word_audio_request(self, data):
        """
        Handle request for word audio pronunciation.
        """
        try:
            reading_content_id = data.get("reading_content_id")
            index = data.get("index")
            # print(reading_content_id, index)

            # logger.info(f"Word audio request - Reading Content ID: {reading_content_id}, Index: {index}")

            if index is None or reading_content_id is None:
                # logger.error("Missing required parameters for word audio request")
                await self.send_error_message(
                    "Missing word index or reading_content_id"
                )
                return

            from praccel.assignment.models import (
                ReadingContent,
                ReadingContentWordsMapping,
                WordContentAudios,
            )

            # Get reading content
            reading_content = await sync_to_async(ReadingContent.objects.get)(
                id=reading_content_id
            )
            # logger.info(f"Reading content found: id={reading_content.id}, title={reading_content.title}")

            # Get word mapping
            word_mapping = await sync_to_async(ReadingContentWordsMapping.objects.get)(
                reading_content=reading_content, index=index
            )

            # Get default audio
            default_audio = await sync_to_async(
                lambda: WordContentAudios.objects.filter(
                    word_content=word_mapping.word_content, default=True
                ).first()
            )()

            if default_audio:
                from praccel.assignment.api.serializers import (
                    WordContentAudioSerializer,
                )

                serializer = await sync_to_async(
                    lambda: WordContentAudioSerializer(default_audio).data[
                        "expert_audio"
                    ]
                )()

                # logger.info(f"Word audio found and serialized")
                await self.send(
                    text_data=json.dumps({"type": "word_audio", "audio": serializer})
                )
                return

            # logger.warning(f"No default audio found for word at index {index}")
            await self.send_error_message("Audio not found for this word")

        except Exception as e:
            # logger.exception(f"Error in handle_word_audio_request: {str(e)}")
            await self.send_error_message(str(e))

    async def send_error_message(self, error_message):
        """
        Send error message to client.
        """
        # logger.error(f"Sending error to client: {error_message}")
        await self.send(
            text_data=json.dumps({"error": error_message, "detail": error_message})
        )

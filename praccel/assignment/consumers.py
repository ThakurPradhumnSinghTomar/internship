# praccel/assignment/consumers.py
import json
from collections import OrderedDict
from io import BytesIO
from json import JSONDecodeError

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.core.files.uploadedfile import InMemoryUploadedFile

from praccel.assignment.utils import (
    convert_mka_bytes_to_wav,
    get_mistake_word_indexes,
    speech_to_text,
    speech_to_text_rest,
    standardize_wav_bytes,
)


class AudioConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(args, kwargs)
        self.audio_data = None

    async def connect(self):
        # print("DEBUG: WebSocket connection established")
        await self.accept()
        # adding site_updates group **
        await self.channel_layer.group_add("site_updates", self.channel_name)

    async def disconnect(self, close_code):
        # print(f"DEBUG: WebSocket disconnected with code: {close_code}")
        self.audio_data = None
        # Clean up on disconnect
        await self.channel_layer.group_discard("site_updates", self.channel_name)
        await self.close()

    async def receive(self, text_data=None, bytes_data=None):
        try:
            data = {}
            if text_data:
                try:
                    data = json.loads(text_data)
                    # print(f"DEBUG: Received text data type: {data.get('type')}")
                except JSONDecodeError as err:
                    print(f"ERROR: JSON decode error: {err.msg}")

            if data.get("type") == "start_recording":
                # print("DEBUG: Starting new recording")
                self.audio_data = bytearray()
                # print("DEBUG: Audio buffer initialized")

            elif data.get("type") == "stop_recording":
                # print("DEBUG: Stop recording received")

                if not hasattr(self, "audio_data") or self.audio_data is None:
                    # print("DEBUG: No audio data found")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "detail": "Something Went Wrong",
                                "error": "Empty recording detected - no audio data",
                            }
                        )
                    )
                    return

                # print(f"DEBUG: Audio data size: {len(self.audio_data)} bytes")

                try:
                    # print("DEBUG: Converting audio data to WAV")
                    audio_bytes = bytes(self.audio_data)
                    if data.get("source") != "app":
                        wav_data = convert_mka_bytes_to_wav(audio_bytes)
                    else:
                        wav_data = standardize_wav_bytes(audio_bytes)
                    if not wav_data:
                        # print("DEBUG: WAV conversion returned empty data")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "detail": "Something Went Wrong",
                                    "error": "Audio conversion failed",
                                }
                            )
                        )
                        return

                    # print("DEBUG: Saving audio data")

                    # Get reading content to check its locale language
                    from praccel.assignment.models import ReadingContent

                    reading_content = await sync_to_async(ReadingContent.objects.get)(
                        id=data.get("reading_content")
                    )
                    locale_language = reading_content.locale_language
                    # print(f"DEBUG: Getting locale language from reading content: {locale_language}")

                    # First check if speech-to-text returns any content using the correct locale
                    azure_response = await speech_to_text_rest(wav_data, locale_language)
                    # transcribed_text = azure_response.get("DisplayText", "").strip()
                    best_match = azure_response["NBest"][
                        0
                    ]  # Most confident transcription
                    transcribed_text = best_match.get("Display", "").strip()
                    # print(f"DEBUG: Speech-to-text result: '{transcribed_text}'")

                    if not transcribed_text:
                        # print("DEBUG: No speech detected in recording")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "detail": "Something Went Wrong",
                                    "error": "No speech detected in recording",
                                }
                            )
                        )
                        return
                    # print("DEBUG: saving audio 1")
                    save_audio = sync_to_async(self.save_audio)
                    # print("DEBUG: saving audio 2")
                    response = await save_audio(wav_data, data, azure_response)
                    # print("DEBUG: audio saved")
                    self.audio_data = bytearray()
                    # response["azure_response"] = azure_response
                    await self.send(text_data=json.dumps(response))

                except Exception as e:
                    # print(f"DEBUG: Error in audio processing: {str(e)}")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "detail": "Something Went Wrong",
                                "error": f"Error processing audio: {str(e)}",
                            }
                        )
                    )
                    return
            elif data.get("type") == "word_audio_request":
                await self.handle_word_audio_request(data)
            elif data.get("type") == "listened_to_expert":
                await self.handle_listened_to_expert(data)

            else:
                if bytes_data:
                    if not hasattr(self, "audio_data") or self.audio_data is None:
                        # print("DEBUG: Initializing audio buffer for incoming data")
                        self.audio_data = bytearray()
                    self.audio_data += bytes_data
                    # print(f"DEBUG: Added {len(bytes_data)} bytes to audio buffer. Total size: {len(self.audio_data)}")

        except Exception as e:
            # print(f"DEBUG: Unexpected error in receive: {str(e)}")
            await self.send(
                text_data=json.dumps(
                    {
                        "detail": "Something Went Wrong",
                        "error": f"Unexpected error: {str(e)}",
                    }
                )
            )
            return

    async def send_error_message(self, message):
        """Helper method to send an error message in JSON format."""
        await self.send(
            text_data=json.dumps({"detail": "Something Went Wrong", "error": message})
        )

    async def handle_word_audio_request(self, data):
        try:
            # Get parameters from query string instead of body for GET request
            reading_content_id = data.get("reading_content_id")
            index = data.get("index")

            # if not index or not reading_content_id:
            #     await self.send_error_message("Missing word_sequence_number or reading_content_id")
            #     return

            from praccel.assignment.models import (
                ReadingContent,
                ReadingContentWordsMapping,
                WordContentAudios,
            )

            reading_content = await sync_to_async(ReadingContent.objects.get)(
                id=reading_content_id
            )
            # print("Sussy baka 1")
            word_mapping = await sync_to_async(ReadingContentWordsMapping.objects.get)(
                reading_content=reading_content, index=index
            )
            # print("Sussy baka 2")
            default_audio = await sync_to_async(
                lambda: WordContentAudios.objects.filter(
                    word_content=word_mapping.word_content, default=True
                ).first()
            )()
            # print("Sussy baka 3")
            if default_audio:
                from praccel.assignment.api.serializers import (
                    WordContentAudioSerializer,
                )

                # print("Susssy baka 4")
                serializer = await sync_to_async(
                    lambda: WordContentAudioSerializer(default_audio).data[
                        "expert_audio"
                    ]
                )()
                # print("SUssy baka 5")
                await self.send(
                    text_data=json.dumps({"type": "word_audio", "audio": serializer})
                )
                return
            await self.send_error_message("Audio not found")
        except Exception as e:
            await self.send_error_message(str(e))

    async def handle_listened_to_expert(self, data):
        try:
            listened_to_expert = data.get("listened_to_expert")
            submission_id = data.get("submission_id")

            if not submission_id:
                await self.send_error_message("Missing submission_id")
                return

            from praccel.assignment.models import SubmittedRecordings

            # Get the record asynchronously
            submitted_recording = await sync_to_async(SubmittedRecordings.objects.get)(
                id=submission_id
            )

            # Update the attribute asynchronously
            await sync_to_async(setattr)(
                submitted_recording, "listened_to_expert", listened_to_expert
            )

            # Save asynchronously - this is the correct way
            await sync_to_async(lambda: submitted_recording.save())()

            # Send confirmation back to client
            await self.send(
                text_data=json.dumps(
                    {"type": "listened_to_expert_confirmation", "success": True}
                )
            )
        except Exception as e:
            await self.send_error_message(
                f"Error updating expert audio state: {str(e)}"
            )

    def save_audio(self, audio_data, data, azure_response):
        from django.contrib.auth import get_user_model
        from django.db.models import Exists, OuterRef

        from praccel.assignment.api.serializers import SubmittedRecordingsSerializer
        from praccel.assignment.models import (
            ReadingContentWordsMapping,
            SubmittedRecordings,
            WordContentAudios,
        )

        User = get_user_model()

        final_submission = True if data.get("is_submitted") in ["true", True] else False

        student = User.objects.get(student__id=data.get("student"))
        listened_to_expert = data.get("listened_to_expert") in ["true", True]
        max_attempts = student.max_attempts

        # print("\nDEBUG AudioConsumer.save_audio:")
        # print(f"Student user: {student}")
        # print(f"Student: {student.student}")
        # print(f"Student section: {student.student.section}")
        # print(f"Section expert: {student.student.section.expert if student.student.section else None}")

        # Add student to context for expert audio resolution
        serializer_context = {"student": student.student}
        # print(f"Created serializer context: {serializer_context}")

        submitted_assignments = SubmittedRecordings.objects.filter(
            assignment_id=data.get("assignment"), student_id=data.get("student")
        )
        if submitted_assignments.filter(is_submitted=True).exists():
            return {
                "detail": "You have already submitted an assignment",
            }
        elif final_submission:
            submitted_assignment = SubmittedRecordings.objects.filter(
                assignment_id=data.get("assignment"),
                student_id=data.get("student"),
            ).first()
            submitted_assignment.is_submitted = final_submission
            if listened_to_expert:
                submitted_assignment.listened_to_expert = True
            submitted_assignment.save()
            submitted_assignment_id = submitted_assignment.id
            # print(f"About to create SubmittedRecordingsSerializer with context: {serializer_context}")
            submitted_assignment = SubmittedRecordingsSerializer(
                submitted_assignment, context=serializer_context
            ).data
            # print(f"About to create SubmittedRecordingsSerializer with context: {serializer_context}")
            submitted_assignment.update(
                total_attempt_counts=submitted_assignments.count(),
                previous_attempts=SubmittedRecordingsSerializer(
                    submitted_assignments.exclude(id=submitted_assignment_id),
                    many=True,
                    context=serializer_context,
                ).data,
            )
            return {
                "detail": "Recording Submitted Successfully.",
                "submitted_assignment": submitted_assignment,
            }
        elif submitted_assignments.filter(is_submitted=False).count() == max_attempts:
            return {
                "detail": f"Attempt can not be submitted as you did {max_attempts} attempts already. "
                "Please do final submission",
            }

        data_file = BytesIO(audio_data)
        data_file.name = "temp_test.wav"
        uploaded_file = InMemoryUploadedFile(
            data_file, None, "temp_test.wav", "audio/wav", len(audio_data), None
        )

        request_data = OrderedDict()
        request_data.update(
            assignment=data.get("assignment"),
            reading_content=data.get("reading_content"),
            student=data.get("student"),
            recording=uploaded_file,
        )
        if listened_to_expert:
            request_data["listened_to_expert"] = True
        # print(f"About to create SubmittedRecordingsSerializer with context: {serializer_context}")
        serializer = SubmittedRecordingsSerializer(
            data=request_data, context=serializer_context
        )
        serializer.is_valid(raise_exception=True)
        submitted_assignment = serializer.save()

        # print("Speech to text started")
        # print("Get mistake word index started")
        # azure_response = speech_to_text(wav_data, locale_language)
        # transcribed_text = azure_response.get("DisplayText", "").strip()
        best_match = azure_response["NBest"][0]  # Most confident transcription
        transcribed_text = best_match.get("Display", "").strip()
        # print(f"DEBUG: Speech-to-text result: '{transcribed_text}'")

        if not transcribed_text:
            # print("DEBUG: No speech detected in recording")
            return {
                "detail": "Something Went Wrong",
                "error": "No speech detected in recording",
            }
        misspelled_word_indexes = get_mistake_word_indexes(
            transcribed_text,
            submitted_assignment.reading_content.content,
        )
        # print(f"got mispelled words: {misspelled_word_indexes}")
        misspelled_words = ReadingContentWordsMapping.objects.filter(
            reading_content_id=data.get("reading_content"),
            index__in=misspelled_word_indexes,
            word_content__expert_audios__default=True,
        )
        # print("Filtered Misspelled Words with Default Audio:")
        # for m in misspelled_words:
        #     print(m.word_content.word, m.word_content.expert_audios.filter(default=True).first())

        # misspelled_default_audios = {}
        # for mapping in misspelled_words:
        #     default_audio = mapping.word_content.expert_audios.filter(default=True).first()
        #     if default_audio:
        #         misspelled_default_audios[mapping.word_content.word] = default_audio.expert_audio.url

        # print(f"got mispelled words: {misspelled_words}")
        submitted_assignment.misspelled_words.add(*misspelled_words)
        total_words = submitted_assignment.reading_content.words.count()
        # print(f"total words : {total_words}")
        correct_words = total_words - submitted_assignment.misspelled_words.count()
        submitted_assignment.score = round((correct_words / total_words) * 100, 2)
        submitted_assignment.stt_response = azure_response
        submitted_assignment.save()

        submitted_assignment = serializer.data
        submitted_assignment.update(
            total_attempt_counts=submitted_assignments.count(),
            previous_attempts=SubmittedRecordingsSerializer(
                submitted_assignments.exclude(id=serializer.data["id"]),
                many=True,
                context=serializer_context,
            ).data,
        )
        return {
            "detail": "Recording Submitted Successfully.",
            "submitted_assignment": submitted_assignment,
        }

    # This handler is called by the broadcast from our signal
    async def send_config_update(self, event):
        """
        Receives a single setting update from the channel layer and
        sends it down to the connected client.
        """
        payload = event[
            "payload"
        ]  # This will be {"key": "SETTING_NAME", "value": new_value}

        await self.send(
            text_data=json.dumps({"type": "config_update", "setting": payload})
        )

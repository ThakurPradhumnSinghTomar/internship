import json
import logging
from io import BytesIO
from json import JSONDecodeError

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.exceptions import ValidationError


from praccel.assignment.utils import (
    convert_mka_bytes_to_wav,
    get_mistake_word_indexes,
    speech_to_text,
    speech_to_text_rest,
)

# Configure detailed logging
logger = logging.getLogger(__name__)


class ClassroomAudioConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.audio_data = None
        self.is_processing = False
        self.recording_started = False
        self.audio_duration = 0
        self.session = None
        self.teacher = None
        self.use_credit = False
        # logger.info("ClassroomAudioConsumer initialized")

    async def connect(self):
        """
        Authenticate user via token from query string before accepting connection.
        Token is passed as: wss://domain/ws/classroom-audio/?token=<access_token>
        Supports both DRF Token and JWT tokens.
        """
        try:
            from django.contrib.auth import get_user_model
            
            User = get_user_model()
            
            # Extract token from query string
            query_string = self.scope.get('query_string', b'').decode()
            token = None
            
            if query_string:
                for param in query_string.split('&'):
                    if param.startswith('token='):
                        token = param.split('=', 1)[1]
                        break
            
            if not token:
                logger.error("WebSocket connection attempt without token")
                await self.close(code=4001, reason="Token required")
                return
            
            # Validate token and get user
            user = None
            
            # Try DRF Token first
            from rest_framework.authtoken.models import Token
            
            try:
                auth_token = await sync_to_async(Token.objects.get)(key=token)
                # Fetch user relationship in sync context to avoid SynchronousOnlyOperation error
                user = await sync_to_async(lambda: auth_token.user)()
                logger.info(f"WebSocket connected via DRF Token - User: {user.username}, Channel: {self.channel_name}")
            except Token.DoesNotExist:
                # Try JWT token if DRF Token fails
                try:
                    from rest_framework_simplejwt.tokens import AccessToken
                    from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
                    
                    # Validate and decode JWT token
                    def validate_jwt():
                        return AccessToken(token)
                    
                    validated_token = await sync_to_async(validate_jwt)()
                    user_id = validated_token.get('user_id')
                    
                    if user_id:
                        user = await sync_to_async(User.objects.get)(id=user_id)
                        logger.info(f"WebSocket connected via JWT - User: {user.username}, Channel: {self.channel_name}")
                    
                except (InvalidToken, TokenError) as e:
                    # Token validation failed (malformed, expired, signature invalid, etc.)
                    logger.error(f"Invalid JWT token: {token[:10]}... - Error: {type(e).__name__}: {str(e)}")
                    await self.close(code=4003, reason="Invalid token")
                    return
                except User.DoesNotExist:
                    # User ID in token doesn't exist in database
                    logger.error(f"User ID from JWT token not found in database: {user_id}")
                    await self.close(code=4003, reason="Invalid token")
                    return
                except Exception as e:
                    # Unexpected server-side errors (DB connectivity, programming errors, etc.)
                    logger.exception(f"Unexpected error during JWT validation: {type(e).__name__}: {str(e)}")
                    await self.close(code=1011, reason="Internal server error")
                    return
            
            if user:
                self.scope['user'] = user
                await self.accept()
            else:
                logger.error(f"Could not authenticate user with token: {token[:10]}...")
                await self.close(code=4003, reason="Invalid token")
                return
        except Exception as e:
            logger.exception(f"Unexpected exception in connect(): {type(e).__name__}: {str(e)}")
            await self.close(code=1011, reason="Internal server error")

    async def disconnect(self, close_code):
        # logger.info(f"WebSocket disconnecting - Channel: {self.channel_name}, Close code: {close_code}")
        self.audio_data = None
        self.recording_started = False
        self.audio_duration = 0
        await self.close()

    async def receive(self, text_data=None, bytes_data=None):
        try:
            # Log incoming data type and size
            # if text_data:
            # logger.debug(f"Received text_data: {text_data[:200]}...")  # Log first 200 chars
            # if bytes_data:
            # logger.debug(f"Received bytes_data: {len(bytes_data)} bytes")

            data = {}
            if text_data:
                try:
                    data = json.loads(text_data)
                    # logger.info(f"Parsed JSON data: {data}")
                except JSONDecodeError as err:
                    # logger.error(f"JSON decode error: {err.msg}, Position: {err.pos}")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "detail": "Invalid data format received.",
                                "error": f"JSON decode error: {err.msg}",
                            }
                        )
                    )
                    return

            # Handle start_recording command
            if data.get("type") == "start_recording":
                session_id = data.get("session_id")
                
                if not session_id:
                    logger.error("[START_RECORDING] Session ID is missing")
                    await self.send(json.dumps({
                        "detail": "Session ID is required to start recording.",
                        "error": "Missing session_id"
                    }))
                    return

                from praccel.classroom.models import ClassroomSession

                try:
                    self.session = await sync_to_async(
                        ClassroomSession.objects.select_related(
                            "teacher__school_branch"
                        ).get
                    )(id=session_id)
                    
                    # Validate session integrity
                    if not self.session.teacher:
                        logger.error(f"[START_RECORDING] ClassroomSession {session_id} has no teacher assigned")
                        await self.send(json.dumps({
                            "detail": "Session is not properly configured with a teacher.",
                            "error": "Session teacher not found"
                        }))
                        return
                        
                except ClassroomSession.DoesNotExist:
                    logger.error(f"[START_RECORDING] ClassroomSession not found for ID: {session_id}")
                    await self.send(json.dumps({
                        "detail": "Invalid classroom session.",
                        "error": "Session not found"
                    }))
                    return
                except Exception as e:
                    logger.error(f"[START_RECORDING] Error loading session: {str(e)}", exc_info=True)
                    await self.send(json.dumps({
                        "detail": "Error loading session details. Please try again.",
                        "error": f"Session load error: {str(e)}"
                    }))
                    return

                # Initialize recording state
                self.audio_data = bytearray()
                self.is_processing = False
                self.recording_started = True
                
                # Determine if credits should be consumed based on TRUSTED server-side state
                # Credits are consumed if school branch has use_credit enabled
                # Note: Client cannot bypass credit consumption by omitting wallet_id
                self.use_credit = self.session.teacher.school_branch.use_credit

                await self.send(json.dumps({
                    "type": "recording_started",
                    "detail": "Recording started successfully"
                }))
                return

            # Handle stop_recording command
            elif data.get("type") == "stop_recording":
                # logger.info("=== STOP RECORDING COMMAND RECEIVED ===")
                # Get audio duration from frontend if sent
                frontend_duration = data.get("audio_duration")
                if frontend_duration:
                    self.audio_duration = float(frontend_duration)

                if self.is_processing:
                    # logger.warning("Already processing audio. Ignoring duplicate 'stop' request.")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "detail": "Audio is already being processed. Please wait.",
                                "error": "Already processing",
                            }
                        )
                    )
                    return

                if not self.recording_started:
                    # logger.error("Stop called but recording was never started")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "detail": "Recording was not started. Please start recording first.",
                                "error": "Invalid state",
                            }
                        )
                    )
                    return

                self.is_processing = True

                # Check if audio data exists and has content
                if not self.audio_data or len(self.audio_data) == 0:
                    logger.error("[STOP_RECORDING] No audio data received")
                    await self.send(
                        text_data=json.dumps(
                            {
                                "detail": "No audio was recorded. Please try again and speak while recording.",
                                "error": "Empty recording detected",
                            }
                        )
                    )
                    self.is_processing = False
                    self.recording_started = False
                    return

                try:
                    # Convert bytearray to bytes
                    audio_bytes = bytes(self.audio_data)

                    # Attempt conversion
                    wav_data = convert_mka_bytes_to_wav(audio_bytes)

                    # Check if conversion was successful
                    if not wav_data or len(wav_data) == 0:
                        logger.error("[STOP_RECORDING] Audio conversion failed - returned empty. Audio format may be unsupported or recording too short.")

                        await self.send(
                            text_data=json.dumps(
                                {
                                    "detail": "The recording was too short or corrupted. Please record for at least 1 second.",
                                    "error": "Audio conversion failed",
                                }
                            )
                        )
                        self.is_processing = False
                        self.recording_started = False
                        return

                    logger.info(f"Audio successfully converted to WAV: {len(wav_data)} bytes")

                    # Get reading content and locale
                    reading_content_id = data.get("reading_content_id")

                    from praccel.assignment.models import ReadingContent

                    # Validate reading_content_id exists
                    if not reading_content_id:
                        logger.error("[STOP_RECORDING] reading_content_id is missing from request data")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "detail": "Reading content ID is required to process the recording.",
                                    "error": "Missing reading_content_id",
                                }
                            )
                        )
                        self.is_processing = False
                        self.recording_started = False
                        return

                    try:
                        # Relax content lookup - if session is active, trust the frontend-provided reading_content_id
                        def get_valid_reading_content(reading_content_id):
                            reading_content = ReadingContent.objects.filter(
                                id=reading_content_id
                            ).first()
                            return reading_content
                        
                        reading_content = await sync_to_async(get_valid_reading_content)(
                            reading_content_id
                        )
                        
                        if not reading_content:
                            logger.error(
                                f"[STOP_RECORDING] ReadingContent not found - ID: {reading_content_id}"
                            )
                            await self.send(
                                text_data=json.dumps(
                                    {
                                        "detail": f"Reading content with ID {reading_content_id} not found.",
                                        "error": "ReadingContent not found",
                                    }
                                )
                            )
                            self.is_processing = False
                            self.recording_started = False
                            return
                        
                    except Exception as reading_lookup_error:
                        logger.exception(f"[STOP_RECORDING] Error validating ReadingContent ID {reading_content_id}: {str(reading_lookup_error)}")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "detail": "Error validating reading content. Please try again.",
                                    "error": f"ReadingContent validation error: {str(reading_lookup_error)}",
                                }
                            )
                        )
                        self.is_processing = False
                        self.recording_started = False
                        return

                    locale_language = reading_content.locale_language

                    # Send to Azure Speech-to-Text
                    # logger.info("Sending audio to Azure Speech-to-Text service...")
                    azure_response = await speech_to_text_rest(wav_data, locale_language)

                    # Log Azure response
                    # if azure_response:
                    # logger.info(f"Azure response received: {json.dumps(azure_response, indent=2)}")
                    # else:
                    # logger.error("Azure response is None or empty")

                    # Get duration from Azure (in ticks) and convert to seconds
                    # azure_duration_ticks = azure_response.get("Duration", 0)
                    # audio_duration_seconds = azure_duration_ticks / 10_000_000.0
                    # logger.info(f"====== AUDIO DURATION (from Azure): {duration_seconds:.2f} seconds ======")

                    # Validate Azure response
                    if (
                        not azure_response
                        or "NBest" not in azure_response
                        or not azure_response["NBest"]
                    ):
                        # logger.error("No speech detected in Azure response")
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "detail": "We couldn't understand the speech in the recording. Please speak clearly and try again.",
                                    "error": "No speech detected in recording",
                                }
                            )
                        )
                        self.is_processing = False
                        self.recording_started = False
                        return

                    # Save audio and process
                    # logger.info("Saving audio and processing submission...")
                    save_audio = sync_to_async(self.save_audio)
                    response = await save_audio(wav_data, data, azure_response)

                    # logger.info(f"Processing complete. Response: {response.get('detail')}")

                    # Clear audio buffer
                    self.audio_data = bytearray()
                    self.recording_started = False

                    # CRITICAL: Always send response with proper type prefix
                    response['type'] = 'submission_response'
                    await self.send(text_data=json.dumps(response))

                except Exception as e:
                    # logger.exception(f"Error processing audio: {str(e)}")
                    logger.error(f"Error processing audio: {str(e)}", exc_info=True)
                    await self.send(
                        text_data=json.dumps(
                            {
                                "type": "error",
                                "detail": "A server error occurred while processing the audio.",
                                "error": f"Error processing audio: {str(e)}",
                            }
                        )
                    )
                finally:
                    # Always reset the flag
                    self.is_processing = False
                    # logger.info("Processing flag reset to False")

            # Handle word_audio_request
            elif data.get("type") == "word_audio_request":
                # logger.info(f"Word audio request received: {data}")
                await self.handle_word_audio_request(data)

            # Handle binary audio data chunks
            else:
                if bytes_data:
                    if not self.recording_started:
                        # logger.warning(f"Received {len(bytes_data)} bytes but recording not started. Ignoring.")
                        return

                    if self.audio_data is None:
                        # logger.warning("Audio buffer was None. Reinitializing...")
                        self.audio_data = bytearray()

                    # Append audio chunk
                    self.audio_data += bytes_data
                    # logger.debug(f"Audio chunk received: {len(bytes_data)} bytes. Total: {len(self.audio_data)} bytes")

                    # Send acknowledgment periodically (every 50KB)
                    if len(self.audio_data) % 51200 < len(bytes_data):
                        await self.send(
                            text_data=json.dumps(
                                {
                                    "type": "recording_progress",
                                    "bytes_received": len(self.audio_data),
                                }
                            )
                        )

        except Exception as e:
            # logger.exception(f"Unexpected error in receive method: {str(e)}")
            await self.send(
                text_data=json.dumps(
                    {
                        "detail": "An unexpected server error occurred.",
                        "error": f"Unexpected error: {str(e)}",
                    }
                )
            )
            self.is_processing = False
            self.audio_data = None
            self.recording_started = False

    def save_audio(self, audio_data, data, azure_response):
        """
        Save audio submission and calculate score.
        Returns response dict with submission details or error.
        """
        from django.contrib.auth import get_user_model

        from praccel.assignment.models import ReadingContentWordsMapping

        from .models import ReadingContent, SessionStudentSubmissionMap
        from .serializers import SessionSubmittedRecordingsSerializer

        User = get_user_model()

        try:
            # Get parameters from payload (per BACKEND_WS_FIX_GUIDE)
            student_id = data.get("student_id")  # Student PK (direct)
            reading_content_id = data.get("reading_content_id")
            session_id = data.get("session_id")
            final_submission = (
                True if data.get("is_submitted") in ["true", True] else False
            )
            user_id = data.get("user_id")  # Teacher/Authorizer ID
            student_user_id = data.get("student_user_id")  # Student User ID (nullable for teacher)
            wallet_id = data.get("wallet_id")  # Optional credit wallet
            
            # Validate required parameters
            if not all([student_id, reading_content_id, session_id]):
                logger.error(f"[SAVE_AUDIO] Missing required parameters - Student: {student_id}, Content: {reading_content_id}, Session: {session_id}")
                return {
                    "detail": "Missing required parameters for audio submission.",
                    "error": "Invalid submission parameters",
                    "attempt_counted": False,
                }
            
            # Get student directly by PK (more efficient than nested User query)
            from praccel.users.models import Student
            student_obj = Student.objects.get(id=student_id)
            max_attempts = student_obj.section.classroom_reading_limit

            # Get transcription and original content
            best_match = azure_response.get("NBest", [{}])[0]
            transcribed_text = best_match.get("Display", "").strip()

            try:
                reading_content = ReadingContent.objects.get(id=reading_content_id)
            except ReadingContent.DoesNotExist:
                logger.error(f"[SAVE_AUDIO] Reading content not found with ID: {reading_content_id}")
                return {
                    "detail": f"Reading content with ID {reading_content_id} not found.",
                    "error": "ReadingContent not found",
                    "attempt_counted": False,
                }
            
            original_content = reading_content.content
            total_words = reading_content.words.count()
            
            # Validate transcription
            if not transcribed_text:
                logger.error(f"[SAVE_AUDIO] No speech detected for student {student_id} on content {reading_content_id}")
                return {
                    "detail": "No clear speech was detected. Please try again.",
                    "error": "No speech detected",
                    "attempt_counted": False,
                }

            # Calculate score
            misspelled_word_indexes = get_mistake_word_indexes(
                transcribed_text, original_content
            )
            correct_words = total_words - len(misspelled_word_indexes)

            score = 0
            if total_words > 0:
                score = round((correct_words / total_words) * 100, 2)

            # Check for zero score
            if score <= 0:
                # logger.warning("Score is zero or negative. Rejecting submission.")
                return {
                    "detail": "The recording could not be scored. Please read more clearly. This attempt will not be counted.",
                    "error": "Zero score",
                    "attempt_counted": False,
                }

            # Check existing submissions
            submitted_assignments = SessionStudentSubmissionMap.objects.filter(
                session_id=session_id,
                student_id=student_id,  # Now correctly using student PK
                reading_content_id=reading_content_id,
            )
            # logger.info(f"Existing submissions: {submitted_assignments.count()}")

            # Check max attempts
            if final_submission and submitted_assignments.count() >= max_attempts:
                # logger.error(f"Max attempts ({max_attempts}) reached")
                return {
                    "detail": f"Attempt cannot be submitted as you did {max_attempts} attempts already.",
                    "error": "Max attempts reached",
                }

            # Create uploaded file
            data_file = BytesIO(audio_data)
            data_file.name = "temp_test.wav"
            uploaded_file = InMemoryUploadedFile(
                data_file, None, "temp_test.wav", "audio/wav", len(audio_data), None
            )
            # logger.info(f"Created uploaded file: {len(audio_data)} bytes")

            # Update or create submission
            if submitted_assignments.exists():
                submitted_assignment = submitted_assignments.order_by(
                    "-submitted_at"
                ).first()
                submitted_assignment.submission_file = uploaded_file
                submitted_assignment.is_submitted = final_submission
                submitted_assignment.save()
                # logger.info(f"Updated existing submission ID: {submitted_assignment.id}")
            else:
                submitted_assignment = SessionStudentSubmissionMap.objects.create(
                    session_id=session_id,
                    student_id=student_id,
                    reading_content_id=reading_content_id,
                    submission_file=uploaded_file,
                    is_submitted=final_submission,
                )
                # logger.info(f"Created new submission ID: {submitted_assignment.id}")

            # Add misspelled words
            misspelled_words = ReadingContentWordsMapping.objects.filter(
                reading_content_id=reading_content_id, index__in=misspelled_word_indexes
            ).distinct()

            submitted_assignment.misspelled_words.add(*misspelled_words)
            submitted_assignment.score = score
            submitted_assignment.stt_response = azure_response
            submitted_assignment.duration = self.audio_duration
            submitted_assignment.save()
            # logger.info(f"Added {misspelled_words.count()} misspelled words to submission")

            # --- CREDIT CONSUMPTION FOR SPECIFIC SCHOOL BRANCH ---
            if final_submission and self.use_credit:
                from praccel.classroom.credits.services import consume_submission_credit

                try:
                    consume_submission_credit(
                        submission=submitted_assignment,
                        teacher=submitted_assignment.session.teacher,
                    )
                except ValidationError as e:
                    # rollback submission if credit fails
                    submitted_assignment.delete()
                    return {
                        "detail": str(e),
                        "error": "Credit limit exceeded",
                        "attempt_counted": False,
                    }


            # Serialize response
            serialized_submission = SessionSubmittedRecordingsSerializer(
                submitted_assignment
            ).data
            total_attempts = submitted_assignments.count() + (
                1 if not submitted_assignments.exists() else 0
            )

            serialized_submission.update(
                {
                    "total_attempt_counts": total_attempts,
                    "previous_attempts": SessionSubmittedRecordingsSerializer(
                        submitted_assignments.exclude(id=submitted_assignment.id),
                        many=True,
                    ).data,
                }
            )

            # logger.info(f"=== SAVE AUDIO COMPLETE - Total attempts: {total_attempts} ===")

            return {
                "detail": "Recording Submitted Successfully.",
                "misspelled_words_indexes": misspelled_word_indexes,
                "submitted_assignment": serialized_submission,
                "attempt_counted": True,
                "score": score,
            }

        except Student.DoesNotExist:
            logger.error(f"[SAVE_AUDIO] Student not found with ID: {student_id}")
            return {
                "detail": "Student not found.",
                "error": "Invalid student ID",
                "attempt_counted": False,
            }
        except ReadingContent.DoesNotExist:
            logger.error(f"Reading content not found with ID: {reading_content_id}")
            return {
                "detail": "Reading content not found.",
                "error": "Invalid reading content ID",
                "attempt_counted": False,
            }
        except Exception as e:
            # logger.exception(f"Error in save_audio: {str(e)}")
            return {
                "detail": "Failed to save recording.",
                "error": str(e),
                "attempt_counted": False,
            }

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

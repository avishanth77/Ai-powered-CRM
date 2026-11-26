"""
Transcription service layer.
Handles audio preprocessing, format validation, and calls the configured AI provider
to perform verbatim Speech-to-Text transcription.
"""
import logging
from ai.audio import MAX_AUDIO_BYTES, validated_audio_mime
from .ai_provider import get_ai_provider, AIProviderException, AIProviderServiceError

logger = logging.getLogger(__name__)

class TranscriptionService:
    """
    Dedicated audio transcription service interfacing with the configured AI provider.
    """

    @staticmethod
    def transcribe(audio_file_or_bytes, mime_type: str = 'audio/webm', filename: str = 'audio.webm') -> str:
        """
        Transcribes the given audio file or bytes into verbatim text with speaker labels.
        """
        audio_bytes = b''
        actual_filename = filename
        actual_mime = mime_type

        if isinstance(audio_file_or_bytes, (bytes, bytearray)):
            audio_bytes = bytes(audio_file_or_bytes)
        elif hasattr(audio_file_or_bytes, 'read'):
            actual_mime = validated_audio_mime(audio_file_or_bytes)
            audio_bytes = audio_file_or_bytes.read(MAX_AUDIO_BYTES + 1)
            actual_filename = audio_file_or_bytes.name
        else:
            raise ValueError("Invalid audio input provided for transcription.")

        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise ValueError("Audio must be no larger than 10 MiB.")
        if not audio_bytes:
            raise ValueError("Audio stream is empty.")

        provider = get_ai_provider()
        try:
            transcript = provider.transcribe_audio(
                audio_bytes=audio_bytes,
                mime_type=actual_mime,
                filename=actual_filename
            )
            return transcript
        except AIProviderException:
            raise
        except Exception as e:
            logger.error(f"Transcription error: {e}", exc_info=True)
            raise AIProviderServiceError(f"Transcription failed: {str(e)}") from e

"""
Optional local transcription using OpenAI Whisper (open-source, free).
Falls back gracefully if Whisper is not installed.
"""

import os
import logging

logger = logging.getLogger("clara_pipeline.transcriber")


def transcribe_audio(audio_path, model_size="base"):
    """
    Transcribe an audio file using local Whisper model.
    
    Args:
        audio_path: Path to audio file
        model_size: Whisper model size (tiny, base, small, medium)
        
    Returns:
        str: Transcript text, or None if transcription fails
    """
    try:
        import whisper
        logger.info(f"Transcribing {audio_path} with Whisper ({model_size})...")
        model = whisper.load_model(model_size)
        result = model.transcribe(audio_path)
        transcript = result["text"]
        logger.info(f"Transcription complete. Length: {len(transcript)} chars")
        return transcript
    except ImportError:
        logger.warning(
            "Whisper not installed. Install with: pip install openai-whisper\n"
            "Falling back to transcript file input."
        )
        return None
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return None


def check_whisper_available():
    """Check if Whisper is available."""
    try:
        import whisper
        return True
    except ImportError:
        return False
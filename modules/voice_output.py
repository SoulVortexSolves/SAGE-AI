"""
SAGE 2.0 — Voice Output Module
===============================
Uses Windows SAPI5 (built-in) for reliable text-to-speech.
Falls back to edge-tts + pygame if SAPI5 is unavailable.

Features:
  - No external audio dependencies needed for primary TTS
  - Background speech queue (never blocks the UI)
  - Speaking callbacks for mic pause/resume
  - Music ducking
  - Rate and volume control
"""

import threading
import queue
import os
import logging
import time

logger = logging.getLogger("sage.voice_output")

# ─── Constants ───────────────────────────────────────────────
DEFAULT_VOICE = "en-US-AndrewNeural"  # Most natural human-sounding male voice
DEFAULT_RATE = 0
DEFAULT_VOLUME = 100


class VoiceOutput:
    """
    Handles text-to-speech using edge-tts (natural neural voices) as primary.
    Falls back to Windows SAPI5 if edge-tts is unavailable.
    """

    def __init__(self, voice=DEFAULT_VOICE, rate=DEFAULT_RATE,
                 volume=DEFAULT_VOLUME, pitch=DEFAULT_VOLUME):
        self._voice_name = voice if isinstance(voice, str) else DEFAULT_VOICE
        self._rate = rate
        self._volume = volume
        self._queue = queue.Queue()
        self._is_speaking = False
        self._stop_requested = False
        self._speaking_state_callback = None
        self._text_callback = None

        # Primary: edge-tts with neural voices
        self._edge_tts_available = False
        self._init_edge_tts()

        # Fallback: SAPI5
        self._sapi_available = False
        if not self._edge_tts_available:
            self._init_sapi()

        # Background speaker thread
        self._speaker_thread = threading.Thread(
            target=self._speaker_loop,
            daemon=True,
            name="VoiceOutput-Speaker"
        )
        self._speaker_thread.start()

        method = "SAPI5" if self._sapi_available else "edge-tts"
        logger.info(f"VoiceOutput initialized — method: {method}, rate: {rate}")

    def _init_sapi(self):
        """Initialize Windows SAPI5 text-to-speech."""
        try:
            import win32com.client
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            voices = voice.GetVoices()
            voice_count = voices.Count
            logger.info(f"SAPI5: {voice_count} voice(s) available")
            for i in range(voice_count):
                v = voices.Item(i)
                name = v.GetDescription()
                lang = v.GetAttribute("Language")
                logger.info(f"  Voice {i}: {name} (lang: {lang})")
            if voice_count > 0:
                self._sapi_available = True
            else:
                logger.warning("SAPI5: No voices found")
        except ImportError:
            logger.info("SAPI5: pywin32 not installed")
            self._sapi_available = False
        except Exception as e:
            logger.warning(f"SAPI5 initialization failed: {e}")
            self._sapi_available = False

    def _init_edge_tts(self):
        """Initialize edge-tts as primary engine."""
        try:
            import edge_tts
            self._edge_tts_available = True
            logger.info("edge-tts: Available (neural voices)")
        except Exception as e:
            logger.warning(f"edge-tts failed: {e}")
            self._edge_tts_available = False

    def set_voice(self, voice):
        """Change the TTS voice."""
        self._voice_name = voice
        logger.info(f"Voice changed to: {voice}")

    def set_rate(self, rate):
        """Change speech rate. SAPI5: -10 to 10."""
        self._rate = rate

    def set_pitch(self, pitch):
        """Change pitch (not supported by SAPI5)."""
        pass

    def set_volume(self, volume):
        """Change volume (0-100 for SAPI5, '+X%' for edge-tts)."""
        if isinstance(volume, str):
            try:
                vol = float(volume.replace("%", "").replace("+", "")) / 100.0 + 1.0
                self._volume = max(0, min(100, int(vol * 100)))
            except (ValueError, AttributeError):
                self._volume = 100
        else:
            self._volume = max(0, min(100, int(volume)))

    def is_speaking(self):
        """Check if currently speaking."""
        return self._is_speaking

    def speak(self, text, priority=False):
        """
        Queue text for speech. Returns immediately.
        """
        if not text or not text.strip():
            return
        text = self._clean_text(text)
        self._queue.put((text, priority))

    def stop(self):
        """Stop current speech and clear the queue."""
        self._stop_requested = True
        self._is_speaking = False

        # Clear queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

        logger.info("Speech stopped and queue cleared")

    def wait_until_done(self, timeout=60):
        """Block until the queue is empty."""
        start = time.time()
        while time.time() - start < timeout:
            if self._queue.empty() and not self._is_speaking:
                return True
            time.sleep(0.1)
        return False

    def set_speaking_callback(self, callback):
        """Set callback for speaking state changes."""
        self._speaking_state_callback = callback

    def set_text_callback(self, callback):
        """Set callback for live word-by-word display."""
        self._text_callback = callback

    def _clean_text(self, text):
        """Clean text for TTS."""
        clean = text.replace("*", "").replace("_", "").replace("`", "")
        clean = clean.replace("**", "").replace("__", "")
        clean = " ".join(clean.split())
        if len(clean) > 4000:
            clean = clean[:3997] + "..."
        return clean

    def _speak_edge_tts(self, text):
        """Speak text using edge-tts neural voices + pygame playback."""
        if not self._edge_tts_available:
            return False

        try:
            import asyncio
            import edge_tts
            import pygame
            import pythoncom
            pythoncom.CoInitialize()
            try:
                audio_dir = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "assets", "audio"
                )
                os.makedirs(audio_dir, exist_ok=True)
                temp_path = os.path.join(audio_dir, f"sage_tts_{int(time.time() * 1000)}.mp3")

                # Use natural neural voice
                communicate = edge_tts.Communicate(text=text, voice=self._voice_name)
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                loop.run_until_complete(communicate.save(temp_path))

                if not os.path.exists(temp_path) or os.path.getsize(temp_path) == 0:
                    logger.error("edge-tts generated empty file")
                    return False

                # Play with pygame
                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=24000, size=-16, channels=1, buffer=4096)

                sound = pygame.mixer.Sound(temp_path)
                sound.play()
                while pygame.mixer.get_busy() and not self._stop_requested:
                    pygame.time.Clock().tick(10)
                sound.stop()

                try:
                    os.remove(temp_path)
                except OSError:
                    pass
                return True
            finally:
                pythoncom.CoUninitialize()
        except Exception as e:
            logger.error(f"edge-tts playback error: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False

    def _speak_sapi5(self, text):
        """Speak text using Windows SAPI5 (fallback)."""
        if not self._sapi_available:
            return False

        try:
            import win32com.client
            import pythoncom
            pythoncom.CoInitialize()
            try:
                voice = win32com.client.Dispatch("SAPI.SpVoice")
                voice.Rate = self._rate
                voice.Volume = self._volume

                voices = voice.GetVoices()
                for i in range(voices.Count):
                    v = voices.Item(i)
                    name = v.GetDescription()
                    if "David" in name:
                        voice.Voice = v
                        break

                voice.Speak(text, 1)
                while voice.WaitUntilDone(100) == 0:
                    if self._stop_requested:
                        voice.Speak("", 2)
                        return True
                return True
            finally:
                pythoncom.CoUninitialize()
        except ImportError as e:
            logger.error(f"SAPI5 import error: {e}")
            return False
        except Exception as e:
            logger.error(f"SAPI5 speech error: {e}")
            return False

    def _speaker_loop(self):
        """Background loop that processes the speech queue."""
        while True:
            try:
                text, priority = self._queue.get(timeout=1)
            except queue.Empty:
                continue

            self._stop_requested = False
            self._is_speaking = True

            if self._speaking_state_callback:
                try:
                    self._speaking_state_callback(True)
                except Exception as e:
                    logger.error(f"Speaking state callback error: {e}")

            logger.info(f"Speaking: {text[:80]}...")

            # Try edge-tts (natural neural voice) first
            success = self._speak_edge_tts(text)
            if not success:
                logger.info("edge-tts failed, trying SAPI5 fallback...")
                success = self._speak_sapi5(text)

            if not success:
                logger.error("All speech synthesis methods failed")

            self._is_speaking = False
            self._stop_requested = False

            if self._speaking_state_callback:
                try:
                    self._speaking_state_callback(False)
                except Exception as e:
                    logger.error(f"Speaking state callback error: {e}")

            self._queue.task_done()

    def cleanup(self):
        """Stop all speech, clear queue, clean up resources."""
        self.stop()
        audio_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets", "audio"
        )
        try:
            if os.path.exists(audio_dir):
                for f in os.listdir(audio_dir):
                    if f.startswith("sage_tts_"):
                        os.remove(os.path.join(audio_dir, f))
        except OSError:
            pass
        logger.info("VoiceOutput cleanup complete")

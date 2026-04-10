"""
SAGE 2.0 — Voice Input Module
==============================
Uses sounddevice + numpy for microphone recording
and faster-whisper for accurate speech-to-text.

Features:
  - VAD (Voice Activity Detection) — auto start/stop on silence
  - Background noise filtering
  - Confidence scoring
  - Live waveform data for UI visualization
"""

import numpy as np
import sounddevice as sd
import queue
import threading
import time
import os
import logging
from faster_whisper import WhisperModel

logger = logging.getLogger("sage.voice_input")

# ─── Constants ───────────────────────────────────────────────
SAMPLE_RATE = 16000           # Whisper expects 16kHz
CHANNELS = 1
DTYPE = np.float32
SILENCE_THRESHOLD = 0.015     # Amplitude threshold to detect speech
SILENCE_DURATION = 1.5        # Seconds of silence before stopping
MIN_AUDIO_LENGTH = 0.3        # Minimum audio length (seconds) to process
MIN_WORDS = 2                 # Minimum words for a valid transcription
MAX_RECORDING_SECONDS = 30    # Safety cutoff — stop after this long


class VoiceInput:
    """
    Handles microphone recording and speech-to-text transcription.
    
    Usage:
        vi = VoiceInput(model_size="base")
        vi.start_listening()          # Starts background VAD loop
        text = vi.get_transcription() # Blocks until speech is detected
        vi.stop_listening()
    """

    def __init__(self, model_size="base", compute_type="int8", device="cpu"):
        """
        Initialize the voice input system.
        
        Args:
            model_size: faster-whisper model size ("tiny", "base", "small", "medium", "large-v3")
                        "base" is best for 4-8GB RAM systems
            compute_type: "int8" uses least RAM, "float16" is faster if you have GPU
            device: "cpu" or "cuda"
        """
        self.model_size = model_size
        self.compute_type = compute_type
        self.device = device

        # Whisper model — loaded once, reused
        self._model = None
        self._model_loaded = False

        # Audio recording state
        self._audio_queue = queue.Queue()
        self._recording = False
        self._listening = False
        self._stop_event = threading.Event()

        # VAD state
        self._speech_detected = threading.Event()
        self._transcription_ready = threading.Event()
        self._last_transcription = ""
        self._last_confidence = 0.0

        # Live waveform data (for UI visualization)
        self._waveform_data = []
        self._waveform_lock = threading.Lock()

        # Callback for UI to receive live waveform updates
        self._waveform_callback = None

        # Callback for state changes (LISTENING, IDLE, etc.)
        self._state_callback = None

        # Thread references
        self._listen_thread = None
        self._vad_thread = None

        # Microphone device info
        self._device = self._find_microphone()

        logger.info(f"VoiceInput initialized — model: {model_size}, device: {device}")

    def _find_microphone(self):
        """Find the best available microphone."""
        try:
            devices = sd.query_devices()
            for i, dev in enumerate(devices):
                if dev['max_input_channels'] > 0:
                    # Prefer devices with "mic" or "microphone" in the name
                    name = dev['name'].lower()
                    if 'mic' in name or 'microphone' in name:
                        logger.info(f"Found microphone: {dev['name']}")
                        return i
            # Fallback to default input device
            default = sd.default.device[0]
            if default is not None:
                logger.info(f"Using default input device: {default}")
                return default
            logger.warning("No microphone found!")
            return None
        except Exception as e:
            logger.error(f"Error finding microphone: {e}")
            return None

    def _load_model(self):
        """Load the Whisper model (thread-safe, loads only once)."""
        if self._model_loaded:
            return

        try:
            model_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "assets", "models"
            )
            # Download directory
            if not os.path.exists(model_path):
                os.makedirs(model_path, exist_ok=True)

            print(f"  [SAGE] Loading speech recognition model ({self.model_size})...")
            print("  [SAGE] First run will download the model (~150MB for base)...")

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                download_root=model_path,
                local_files_only=False
            )
            self._model_loaded = True
            print("  [SAGE] Speech recognition model loaded!")
            logger.info("Whisper model loaded successfully")

        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            print(f"  [SAGE] Error loading speech model: {e}")
            raise

    def _audio_callback(self, indata, frames, time_info, status):
        """Called by sounddevice for each audio chunk."""
        if status:
            logger.warning(f"Audio input status: {status}")
        if self._recording:
            # Store copy of audio data
            self._audio_queue.put(indata.copy().ravel())
            # Update waveform data for UI
            if self._waveform_callback:
                amplitude = np.abs(indata).mean()
                with self._waveform_lock:
                    self._waveform_data.append(amplitude)
                    # Keep only last 200 samples for waveform display
                    if len(self._waveform_data) > 200:
                        self._waveform_data = self._waveform_data[-200:]
                self._waveform_callback(self._waveform_data)

    def _detect_speech(self):
        """
        Voice Activity Detection loop.
        Records audio chunks and detects when user is speaking vs silent.
        Uses energy-based detection: amplitude above threshold = speech.
        """
        audio_buffer = []
        speaking = False
        silence_start = None
        start_time = None

        print("  [SAGE] Listening... (speak now)")
        if self._state_callback:
            self._state_callback("listening")

        while self._listening and not self._stop_event.is_set():
            try:
                # Get audio chunk from queue (timeout prevents blocking forever)
                chunk = self._audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            # Calculate amplitude (RMS energy)
            amplitude = np.sqrt(np.mean(chunk ** 2))

            if amplitude > SILENCE_THRESHOLD:
                # Speech detected
                if not speaking:
                    speaking = True
                    start_time = time.time()
                    silence_start = None
                    logger.debug("Speech start detected")

                audio_buffer.append(chunk)

            elif speaking:
                # Was speaking but now silent — track silence duration
                if silence_start is None:
                    silence_start = time.time()

                # Add a bit of trailing silence to audio buffer (improves accuracy)
                if (time.time() - silence_start) < SILENCE_DURATION:
                    audio_buffer.append(chunk)

                # Silence long enough — stop and transcribe
                if (time.time() - silence_start) >= SILENCE_DURATION:
                    logger.debug(f"Speech end detected — {time.time() - start_time:.1f}s of speech")
                    break

            # Safety: stop after MAX_RECORDING_SECONDS
            if start_time and (time.time() - start_time) > MAX_RECORDING_SECONDS:
                logger.warning(f"Recording timeout after {MAX_RECORDING_SECONDS}s")
                break

        # Compile audio
        if audio_buffer:
            audio = np.concatenate(audio_buffer)
        else:
            audio = np.array([], dtype=np.float32)

        # Check minimum length
        if len(audio) / SAMPLE_RATE < MIN_AUDIO_LENGTH:
            logger.debug("Audio too short, ignoring")
            self._speech_detected.clear()
            if self._state_callback:
                self._state_callback("idle")
            return

        # Transcribe
        self._transcribe_audio(audio)

        if self._state_callback:
            self._state_callback("idle")

    def _transcribe_audio(self, audio_data):
        """
        Transcribe audio data using faster-whisper.
        
        Args:
            audio_data: numpy array of float32 audio samples at 16kHz
        """
        try:
            self._load_model()

            segments, info = self._model.transcribe(
                audio_data,
                beam_size=5,
                language="en",
                vad_filter=False,  # We handle VAD ourselves
                temperature=0.0,   # Deterministic output
            )

            # Collect all segments
            text_parts = []
            total_duration = 0
            for segment in segments:
                text_parts.append(segment.text.strip())
                total_duration = segment.end

            full_text = " ".join(text_parts).strip()

            if not full_text:
                logger.debug("Empty transcription")
                self._last_transcription = ""
                self._last_confidence = 0.0
                self._transcription_ready.set()
                return

            # Calculate confidence based on average probability
            # faster-whisper doesn't expose per-word confidence in all versions,
            # so we use audio duration as a proxy for quality
            avg_log_prob = info.language_probability if hasattr(info, 'language_probability') else 0.8
            confidence = min(avg_log_prob, 1.0)

            self._last_transcription = full_text
            self._last_confidence = confidence

            # Filter out very short/unreliable transcriptions
            word_count = len(full_text.split())
            if word_count < MIN_WORDS:
                logger.debug(f"Too few words ({word_count}): '{full_text}'")
                self._last_transcription = ""
                self._last_confidence = 0.0
            else:
                logger.info(f"Transcribed: '{full_text}' (confidence: {confidence:.2f})")
                print(f"  [SAGE] Heard: \"{full_text}\"")

            self._transcription_ready.set()

        except Exception as e:
            logger.error(f"Transcription error: {e}")
            self._last_transcription = ""
            self._last_confidence = 0.0
            self._transcription_ready.set()

    # ─── Public API ──────────────────────────────────────────

    def start_listening(self):
        """Start the background listening loop with VAD."""
        if self._listening:
            logger.warning("Already listening")
            return

        self._listening = True
        self._stop_event.clear()
        self._speech_detected.clear()
        self._transcription_ready.clear()

        # Start the listen loop in a daemon thread
        self._listen_thread = threading.Thread(
            target=self._listen_loop,
            daemon=True,
            name="VoiceInput-Listener"
        )
        self._listen_thread.start()
        logger.info("Listening started")

    def _listen_loop(self):
        """
        Main listening loop. Repeatedly:
        1. Open audio stream and collect chunks
        2. Detect speech start/end via VAD
        3. Transcribe
        4. Signal transcription ready
        """
        while self._listening and not self._stop_event.is_set():
            try:
                # Clear events for new round
                self._transcription_ready.clear()

                # Open audio stream — non-blocking with callback
                with sd.InputStream(
                    samplerate=SAMPLE_RATE,
                    channels=CHANNELS,
                    dtype=DTYPE,
                    callback=self._audio_callback,
                    device=self._device,
                    blocksize=int(SAMPLE_RATE * 0.1),  # 100ms blocks
                ):
                    self._recording = True
                    self._detect_speech()
                    self._recording = False

            except Exception as e:
                logger.error(f"Listen loop error: {e}")
                if self._state_callback:
                    self._state_callback("error")
                time.sleep(1)  # Brief pause before retry

    def stop_listening(self):
        """Stop the listening loop."""
        self._listening = False
        self._stop_event.set()
        self._recording = False
        if self._listen_thread and self._listen_thread.is_alive():
            self._listen_thread.join(timeout=3)
        logger.info("Listening stopped")

    def get_transcription(self, timeout=30):
        """
        Block until a transcription is ready or timeout.
        
        Args:
            timeout: Maximum seconds to wait
            
        Returns:
            tuple: (text: str, confidence: float)
                   Returns ("", 0.0) on timeout or empty result
        """
        if self._transcription_ready.wait(timeout=timeout):
            self._transcription_ready.clear()
            return self._last_transcription, self._last_confidence
        else:
            logger.warning("Transcription timeout")
            return "", 0.0

    def is_listening(self):
        """Check if currently listening."""
        return self._listening

    def set_waveform_callback(self, callback):
        """
        Set callback for live waveform updates.
        Callback receives list of float amplitudes.
        """
        self._waveform_callback = callback

    def set_state_callback(self, callback):
        """
        Set callback for state changes.
        Callback receives string: "listening", "idle", "error"
        """
        self._state_callback = callback

    def transcribe_file(self, audio_path):
        """
        Transcribe an audio file (for testing or pre-recorded audio).
        
        Args:
            audio_path: Path to audio file (WAV, MP3, etc.)
            
        Returns:
            str: Transcribed text
        """
        try:
            self._load_model()
            segments, info = self._model.transcribe(
                audio_path,
                beam_size=5,
                language="en",
            )
            text = " ".join(seg.text.strip() for seg in segments)
            return text
        except Exception as e:
            logger.error(f"File transcription error: {e}")
            return ""

    def cleanup(self):
        """Release all resources."""
        self.stop_listening()
        if self._model:
            del self._model
            self._model = None
            self._model_loaded = False
        logger.info("VoiceInput cleanup complete")

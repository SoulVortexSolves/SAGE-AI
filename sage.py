"""
SAGE 2.0 — Main Entry Point
=============================
Synthetic Adaptive Guidance Engine
Production-Ready Personal AI Assistant

This file orchestrates all modules:
  - Initializes all subsystems
  - Handles face recognition login
  - Runs the main interaction loop
  - Routes voice/text input through the brain
  - Coordinates PC control, music, email, calendar
  - Manages the UI with real-time updates
  - Handles errors gracefully with auto-restart
  - Logs everything for debugging

Usage:
    python sage.py
"""

import os
import sys
import json
import time
import logging
import threading
import traceback
from datetime import datetime

# ─── Add modules to path ────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ─── Setup Logging ──────────────────────────────────────────
LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOGS_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(LOGS_DIR, "sage_errors.log"), encoding="utf-8"),
    ]
)
logger = logging.getLogger("sage.main")

# ─── Config Loading ─────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "config.json")


def load_config() -> dict:
    """Load configuration from config/config.json, falling back to .env for API keys."""
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r") as f:
                config = json.load(f)

            # If API key is empty in config, try to load from .env file
            if not config.get("anthropic", {}).get("api_key", ""):
                env_path = os.path.join(os.path.dirname(CONFIG_PATH), "..", ".env")
                if os.path.exists(env_path):
                    try:
                        with open(env_path, "r") as f:
                            for line in f:
                                line = line.strip()
                                if line.startswith("CLAUDE_API_KEY=") and "=" in line:
                                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                                    if key:
                                        config["anthropic"]["api_key"] = key
                                        logger.info("Loaded Anthropic API key from .env file")
                                        break
                    except Exception as e:
                        logger.error(f"Error loading .env file: {e}")

            return config
        except Exception as e:
            logger.error(f"Error loading config: {e}")

    # Return defaults if config not found
    return {
        "anthropic": {"api_key": "", "model": "claude-opus-4-20250514"},
        "voice": {"tts_voice": "en-US-GuyNeural", "stt_model_size": "base"},
        "general": {"user_name": "sir", "user_city": ""},
    }


# ─── SAGE Engine ────────────────────────────────────────────
class SAGEEngine:
    """
    Main SAGE engine — orchestrates all modules.
    """

    def __init__(self):
        """Initialize all subsystems."""
        self._config = load_config()
        self._running = False
        self._mic_paused = False  # Track if mic is paused during speech

        # Module references
        self._voice_input = None
        self._voice_output = None
        self._brain = None
        self._memory = None
        self._web_search = None
        self._pc_control = None
        self._music = None
        self._email = None
        self._calendar = None
        self._face_rec = None
        self._camera_vision = None
        self._screen_reader = None
        self._ui = None

        # Background threads
        self._stats_thread = None
        self._music_eq_thread = None

        print("\n" + "=" * 60)
        print("  SAGE 2.0 — Initializing Systems...")
        print("=" * 60 + "\n")

    def initialize(self):
        """Initialize all subsystems in order."""
        try:
            # 1. Memory (needed by brain)
            self._init_memory()

            # 2. Web Search
            self._init_web_search()

            # 3. PC Control
            self._init_pc_control()

            # 4. Music
            self._init_music()

            # 5. Email
            self._init_email()

            # 6. Calendar
            self._init_calendar()

            # 7. Brain (needs memory, search, pc)
            self._init_brain()

            # 8. Voice Input
            self._init_voice_input()

            # 9. Voice Output
            self._init_voice_output()

            # 10. Camera Vision
            self._init_camera_vision()

            # 11. Screen Reader
            self._init_screen_reader()

            # 12. Face Recognition (before UI)
            self._init_face_recognition()

            # 13. UI (last — depends on everything else)
            self._init_ui()

            print("\n  [SAGE] All systems initialized successfully!\n")

        except Exception as e:
            logger.error(f"Initialization error: {e}")
            logger.error(traceback.format_exc())
            print(f"\n  [SAGE] WARNING: Some systems failed to initialize: {e}")
            print("  [SAGE] SAGE will still try to run with available systems.\n")

    # ─── Subsystem Initializers ──────────────────────────────

    def _init_memory(self):
        """Initialize the memory system."""
        print("  [SAGE] Initializing Memory...")
        try:
            from modules.memory import Memory
            self._memory = Memory()
            print(f"  [SAGE] Memory loaded — {self._memory.get_fact_count()} facts")
        except Exception as e:
            logger.error(f"Memory init failed: {e}")
            print(f"  [SAGE] Memory unavailable: {e}")

    def _init_web_search(self):
        """Initialize web search."""
        print("  [SAGE] Initializing Web Search...")
        try:
            from modules.web_search import WebSearch
            user_city = self._config.get("general", {}).get("user_city", "")
            self._web_search = WebSearch(user_city=user_city)
            if self._web_search.is_available():
                print("  [SAGE] Web Search ready")
            else:
                print("  [SAGE] Web Search unavailable (duckduckgo-search not installed)")
        except Exception as e:
            logger.error(f"Web Search init failed: {e}")

    def _init_pc_control(self):
        """Initialize PC control."""
        print("  [SAGE] Initializing PC Control...")
        try:
            from modules.pc_control import PCControl
            self._pc_control = PCControl()
            print("  [SAGE] PC Control ready")
        except Exception as e:
            logger.error(f"PC Control init failed: {e}")

    def _init_music(self):
        """Initialize music player."""
        print("  [SAGE] Initializing Music...")
        try:
            from modules.music import MusicPlayer
            self._music = MusicPlayer()
            print("  [SAGE] Music player ready")
        except Exception as e:
            logger.error(f"Music init failed: {e}")

    def _init_email(self):
        """Initialize email."""
        print("  [SAGE] Initializing Email...")
        try:
            from modules.email_control import EmailControl
            self._email = EmailControl()
            if self._email.is_available():
                print(f"  [SAGE] Email ready — {self._email.get_unread_count()} unread")
            else:
                print("  [SAGE] Email not configured (skipping)")
        except Exception as e:
            logger.error(f"Email init failed: {e}")

    def _init_calendar(self):
        """Initialize calendar."""
        print("  [SAGE] Initializing Calendar...")
        try:
            from modules.calendar_control import CalendarControl
            check_interval = self._config.get("calendar", {}).get("check_interval_minutes", 30) * 60
            self._calendar = CalendarControl(check_interval=check_interval)
            if self._calendar.is_available():
                print("  [SAGE] Calendar ready")
            else:
                print("  [SAGE] Calendar not configured (skipping)")
        except Exception as e:
            logger.error(f"Calendar init failed: {e}")

    def _init_brain(self):
        """Initialize the AI brain."""
        print("  [SAGE] Initializing AI Brain...")
        try:
            from modules.brain import Brain
            api_key = self._config.get("anthropic", {}).get("api_key", "")
            model = self._config.get("anthropic", {}).get("model", "claude-opus-4-20250514")

            if not api_key:
                print("  [SAGE] WARNING: No Anthropic API key set!")
                print("  [SAGE] Set it in config/config.json or SAGE won be able to think.")
            else:
                print(f"  [SAGE] Using model: {model}")

            self._brain = Brain(
                api_key=api_key,
                model=model,
                memory_module=self._memory,
                web_search_module=self._web_search,
                pc_control_module=self._pc_control,
                music_module=self._music,
                email_module=self._email,
                calendar_module=self._calendar,
                camera_vision_module=self._camera_vision,
                screen_reader_module=self._screen_reader,
                config=self._config,
            )
            self._brain.set_state_callback(self._on_brain_state_change)
            print("  [SAGE] AI Brain ready")
        except Exception as e:
            logger.error(f"Brain init failed: {e}")
            print(f"  [SAGE] Brain unavailable: {e}")

    def _init_voice_input(self):
        """Initialize voice input (microphone + speech recognition)."""
        print("  [SAGE] Initializing Voice Input...")
        try:
            from modules.voice_input import VoiceInput
            model_size = self._config.get("voice", {}).get("stt_model_size", "base")
            self._voice_input = VoiceInput(model_size=model_size)
            self._voice_input.set_waveform_callback(self._on_waveform_update)
            self._voice_input.set_state_callback(self._on_voice_state_change)
            print("  [SAGE] Voice Input ready")
        except Exception as e:
            logger.error(f"Voice Input init failed: {e}")
            print(f"  [SAGE] Voice Input unavailable: {e}")

    def _init_voice_output(self):
        """Initialize voice output (text-to-speech)."""
        print("  [SAGE] Initializing Voice Output...")
        try:
            from modules.voice_output import VoiceOutput
            voice = self._config.get("voice", {}).get("tts_voice", "en-US-GuyNeural")
            self._voice_output = VoiceOutput(voice=voice)
            self._voice_output.set_speaking_callback(self._on_speaking_state_change)
            print("  [SAGE] Voice Output ready")
        except Exception as e:
            logger.error(f"Voice Output init failed: {e}")

    def _init_camera_vision(self):
        """Initialize camera vision."""
        print("  [SAGE] Initializing Camera Vision...")
        try:
            from modules.camera_vision import CameraVision
            self._camera_vision = CameraVision()
            if self._camera_vision.is_available():
                print("  [SAGE] Camera Vision ready")
            else:
                print("  [SAGE] Camera not available")
        except Exception as e:
            logger.error(f"Camera Vision init failed: {e}")

    def _init_screen_reader(self):
        """Initialize screen reader."""
        print("  [SAGE] Initializing Screen Reader...")
        try:
            from modules.screen_reader import ScreenReader
            self._screen_reader = ScreenReader()
            if self._screen_reader.is_available():
                print("  [SAGE] Screen Reader ready")
            else:
                print("  [SAGE] Screen Reader unavailable")
        except Exception as e:
            logger.error(f"Screen Reader init failed: {e}")

    def _init_face_recognition(self):
        """Initialize face recognition and perform login."""
        print("  [SAGE] Initializing Face Recognition...")
        try:
            from modules.face_recognition import FaceRecognition
            self._face_rec = FaceRecognition()

            if self._face_rec.is_available():
                if not self._face_rec.is_registered():
                    print("  [SAGE] No face registered — starting registration...")
                    self._face_rec.register_face(user_name=self._config.get("general", {}).get("user_name", "User"))

                # Perform verification
                result = self._face_rec.verify()
                if result == "recognized":
                    name = self._face_rec.get_user_name()
                    print(f"  [SAGE] Identity confirmed. Welcome back, {name}.")
                    # Update config with recognized name
                    self._config["general"]["user_name"] = name.lower()
                elif result == "denied":
                    print("  [SAGE] Access denied. Could not verify identity.")
                    # Still allow running — don't block entirely
                elif result == "no_camera":
                    print("  [SAGE] No camera — skipping face recognition.")
            else:
                print("  [SAGE] Face recognition not available — skipping.")

        except Exception as e:
            logger.error(f"Face Recognition init failed: {e}")
            print(f"  [SAGE] Face recognition skipped: {e}")

    def _init_ui(self):
        """Initialize the user interface."""
        print("  [SAGE] Initializing UI...")
        try:
            from modules.ui import SAGEUI
            self._ui = SAGEUI(config=self._config)
            self._ui.set_callbacks(
                on_message=self._handle_user_message,
                on_voice_input=self._start_voice_input,
                on_stop=self._stop_current_action,
                on_settings=self._handle_settings,
                on_quick_action=self._handle_quick_action,
            )

            # Update system indicators
            self._update_system_indicators()

            print("  [SAGE] UI initialized")
        except Exception as e:
            logger.error(f"UI init failed: {e}")
            print(f"  [SAGE] UI failed: {e}")
            print("  [SAGE] SAGE cannot run without UI.")
            sys.exit(1)

    # ─── System Indicators ───────────────────────────────────

    def _update_system_indicators(self):
        """Update which systems are shown as active in the UI."""
        if not self._ui:
            return

        indicators = {
            "voice": self._voice_input is not None,
            "brain": self._brain is not None,
            "memory": self._memory is not None,
            "search": self._web_search is not None and self._web_search.is_available(),
            "pc": self._pc_control is not None,
            "music": self._music is not None,
            "email": self._email is not None and self._email.is_available(),
            "calendar": self._calendar is not None and self._calendar.is_available(),
            "vision": self._camera_vision is not None and self._camera_vision.is_available(),
            "screen": self._screen_reader is not None and self._screen_reader.is_available(),
        }

        for key, active in indicators.items():
            self._ui.update_system_indicator(key, active)

    # ─── Startup Sequence ────────────────────────────────────

    def startup_sequence(self):
        """Run the daily briefing and startup sequence."""
        name = self._config.get("general", {}).get("user_name", "sir")
        hour = datetime.now().hour

        # Greeting
        if hour < 12:
            greeting = "Good morning"
        elif hour < 18:
            greeting = "Good afternoon"
        else:
            greeting = "Good evening"

        # Build briefing
        briefing_parts = [f"{greeting}, {name}."]

        # Date
        date_str = datetime.now().strftime("%A, %B %d, %Y")
        briefing_parts.append(f"It's {date_str}.")

        # Weather (via web search)
        if self._web_search and self._web_search.is_available():
            user_city = self._config.get("general", {}).get("user_city", "")
            if user_city:
                try:
                    weather = self._web_search.search_weather(user_city)
                    if weather:
                        briefing_parts.append(f"Weather update: {weather[:100]}...")
                except Exception:
                    pass

        # Calendar briefing
        if self._calendar and self._calendar.is_available():
            try:
                cal_briefing = self._calendar.get_daily_briefing()
                briefing_parts.append(cal_briefing)
            except Exception:
                pass

        # Email briefing
        if self._email and self._email.is_available():
            try:
                email_briefing = self._email.get_startup_summary()
                briefing_parts.append(email_briefing)
            except Exception:
                pass

        # Speak the briefing
        briefing = "\n".join(briefing_parts)
        logger.info(f"Startup briefing: {briefing}")

        # Show in UI
        if self._ui:
            self._ui.add_message("sage", briefing)
            self._ui.set_system_status("speaking")

        if self._voice_output:
            self._voice_output.speak(briefing)

    # ─── Core Interaction Loop ───────────────────────────────

    def _handle_user_message(self, text: str):
        """
        Process a user message (from text input or voice).
        This is the main routing function — decides what to do with the input.
        """
        if not text or not text.strip():
            return

        text = text.strip()
        logger.info(f"User message: {text}")

        # Show user message in UI
        if self._ui:
            self._ui.add_message("user", text)

        # Record usage pattern
        if self._memory:
            try:
                self._memory.record_usage()
            except Exception:
                pass

        # ── Step 1: Check for PC control commands ──
        if self._pc_control:
            try:
                pc_cmd = self._pc_control.detect_pc_command(text)
                if pc_cmd:
                    logger.info(f"PC command detected: {pc_cmd['action']} / {pc_cmd['target']}")

                    # Check for compound (multi-step) commands
                    compound = pc_cmd.get("compound_commands", [])
                    if len(compound) > 1:
                        # Execute all commands in sequence
                        logger.info(f"Compound command detected: {len(compound)} steps")
                        message = self._pc_control.execute_compound_commands(compound)
                        if self._ui:
                            self._ui.add_message("sage", message)
                        if self._voice_output:
                            self._voice_output.speak(message)
                        return

                    # Handle single command
                    result = self._pc_control.execute_command(pc_cmd)
                    message = result.get("message", "")

                    if message == "CONFIRM_REQUIRED":
                        # Ask for confirmation
                        confirm_text = result.get("confirm_text", "Are you sure? Say 'yes' to confirm.")
                        if self._ui:
                            self._ui.add_message("sage", confirm_text)
                        if self._voice_output:
                            self._voice_output.speak(confirm_text)

                        # Store the pending action for confirmation
                        self._pending_confirm_action = result.get("confirm_action")
                        self._awaiting_confirmation = True
                        return
                    else:
                        # Execute immediately
                        if self._ui:
                            self._ui.add_message("sage", message)
                        if self._voice_output:
                            self._voice_output.speak(message)
                        return
            except Exception as e:
                logger.error(f"PC command detection error: {e}")

        # ── Step 2: Check for music commands ──
        music_result = self._detect_music_command(text)
        if music_result:
            if self._ui:
                self._ui.add_message("sage", music_result)
            if self._voice_output:
                self._voice_output.speak(music_result)
            return

        # ── Step 3: Check for email commands ──
        email_result = self._detect_email_command(text)
        if email_result:
            if self._ui:
                self._ui.add_message("sage", email_result)
            if self._voice_output:
                self._voice_output.speak(email_result)
            return

        # ── Step 4: Check for calendar commands ──
        cal_result = self._detect_calendar_command(text)
        if cal_result:
            if self._ui:
                self._ui.add_message("sage", cal_result)
            if self._voice_output:
                self._voice_output.speak(cal_result)
            return

        # ── Step 5: Check for vision commands ──
        vision_result = self._detect_vision_command(text)
        if vision_result:
            # Don't return — we still want Claude's analysis
            pass

        # ── Step 6: Check for screen reading commands ──
        screen_result = self._detect_screen_command(text)
        if screen_result:
            pass

        # ── Step 7: Check for quick responses (no API call needed) ──
        if self._brain:
            quick = self._brain.quick_response(text)
            if quick:
                if self._ui:
                    self._ui.add_message("sage", quick)
                if self._voice_output:
                    self._voice_output.speak(quick)
                return

        # ── Step 8: Web search if needed ──
        web_results = None
        if self._web_search and self._web_search.needs_search(text):
            try:
                self._ui.show_status_message("Searching the web...")
                web_results = self._web_search.search(text)
            except Exception as e:
                logger.error(f"Web search error: {e}")

        # ── Step 9: Send to Claude ──
        if self._brain:
            try:
                response = self._brain.ask(
                    text,
                    stream=True,
                    on_word=self._on_response_word,
                    web_results=web_results,
                    vision_data=vision_result,
                    screen_data=screen_result,
                )

                # Reset streaming state in UI
                if self._ui:
                    self._ui._streaming_response = False

                # Speak the response
                if self._voice_output and response:
                    self._voice_output.speak(response)

                # Save conversation summary
                if self._memory:
                    try:
                        self._memory.save_conversation(
                            topic=text[:50],
                            summary=response[:100],
                            user_message=text,
                            sage_response=response,
                        )
                    except Exception:
                        pass

            except Exception as e:
                logger.error(f"Brain error: {e}")
                error_msg = "I'm having trouble thinking right now. Let me try again in a moment."
                if self._ui:
                    self._ui.add_message("sage", error_msg)
                if self._voice_output:
                    self._voice_output.speak(error_msg)

    def _on_response_word(self, word: str):
        """
        Called for each word of the Claude response.
        Streams to UI and queues for speech.
        """
        # Add to UI streaming
        if self._ui:
            self._ui.add_message("sage", word, stream=True)

    # ─── Command Detectors ───────────────────────────────────

    def _detect_music_command(self, text: str) -> str:
        """Detect music-related commands."""
        if not self._music:
            return None

        text_lower = text.lower().strip()

        if any(kw in text_lower for kw in ["play", "listen to", "start playing"]):
            # Extract song name
            for kw in ["play", "listen to", "start playing"]:
                if kw in text_lower:
                    song = text_lower.split(kw, 1)[1].strip()
                    if song:
                        self._music.play_song(song)
                        return f"Playing {song.title()} now."
            return "What song would you like me to play?"

        elif text_lower in ("pause", "pause music", "pause song"):
            self._music.pause()
            return "Music paused."

        elif text_lower in ("resume", "resume music", "continue", "continue playing"):
            self._music.resume_play()
            return "Music resumed."

        elif text_lower in ("stop music", "stop the music", "stop playing"):
            self._music.stop()
            return "Music stopped."

        elif text_lower in ("next", "next song", "skip"):
            if self._music.next_song():
                song = self._music.get_current_song()
                return f"Playing next: {song.get('title', 'Unknown')}."
            return "No more songs in the queue."

        elif text_lower in ("previous", "previous song", "go back"):
            if self._music.previous_song():
                song = self._music.get_current_song()
                return f"Playing previous: {song.get('title', 'Unknown')}."
            return "No previous song."

        elif "volume up" in text_lower and "music" in text_lower:
            self._music.volume_up()
            return "Music volume up."

        elif "volume down" in text_lower and "music" in text_lower:
            self._music.volume_down()
            return "Music volume down."

        elif any(kw in text_lower for kw in ["what song", "what's playing", "now playing"]):
            song = self._music.get_current_song()
            if song:
                return f"Currently playing: {song.get('title', 'Unknown')} by {song.get('channel', 'Unknown')}."
            return "No music is playing."

        elif "repeat" in text_lower or "shuffle" in text_lower:
            if "repeat" in text_lower:
                state = self._music.toggle_repeat()
                return f"Repeat {'on' if state else 'off'}."
            else:
                state = self._music.toggle_shuffle()
                return f"Shuffle {'on' if state else 'off'}."

        return None

    def _detect_email_command(self, text: str) -> str:
        """Detect email commands."""
        if not self._email or not self._email.is_available():
            return None

        text_lower = text.lower().strip()

        if any(kw in text_lower for kw in ["check email", "check emails", "any email", "unread email"]):
            unread = self._email.get_unread_count()
            if unread == -1:
                return "I couldn't check your email right now."
            elif unread == 0:
                return "No unread emails — your inbox is clean."
            elif unread == 1:
                return "You have 1 unread email."
            else:
                emails = self._email.get_emails(limit=5)
                summary = f"You have {unread} unread emails. "
                if emails:
                    summary += "Latest: " + ", ".join(
                        e.get("subject", "No subject") for e in emails[:3]
                    )
                return summary

        elif "read email" in text_lower or "read my email" in text_lower:
            emails = self._email.get_emails(limit=5)
            if not emails:
                return "No emails found in your inbox."
            result = "Here are your latest emails:\n"
            for i, e in enumerate(emails[:5], 1):
                result += f"{i}. From: {e.get('sender', 'Unknown')} — {e.get('subject', 'No subject')}\n"
            return result

        elif "send email" in text_lower or "send an email" in text_lower:
            return "I'll need more details. Who should I send it to, and what should it say?"

        return None

    def _detect_calendar_command(self, text: str) -> str:
        """Detect calendar commands."""
        if not self._calendar or not self._calendar.is_available():
            return None

        text_lower = text.lower().strip()

        if any(kw in text_lower for kw in ["today schedule", "schedule today", "today events", "what's on today"]):
            events = self._calendar.get_today_events()
            if not events:
                return "No events on your calendar today — you're free."
            return f"Today's schedule:\n" + self._calendar.format_events_list(events)

        elif any(kw in text_lower for kw in ["tomorrow schedule", "schedule tomorrow", "tomorrow events"]):
            events = self._calendar.get_tomorrow_events()
            if not events:
                return "Nothing scheduled for tomorrow."
            return f"Tomorrow's schedule:\n" + self._calendar.format_events_list(events)

        elif any(kw in text_lower for kw in ["this week", "week schedule", "weekly schedule"]):
            events = self._calendar.get_week_events()
            if not events:
                return "No events this week."
            return f"This week's schedule:\n" + self._calendar.format_events_list(events)

        elif any(kw in text_lower for kw in ["next meeting", "next event", "what's next"]):
            event = self._calendar.get_next_event()
            if not event:
                return "No upcoming events in the next 24 hours."
            start = event.get("start")
            time_str = start.strftime("%I:%M %p") if start else "Unknown time"
            return f"Next: {event.get('summary', 'Unknown')} at {time_str}."

        elif any(kw in text_lower for kw in ["add event", "add to calendar", "schedule ", "remind me"]):
            return "Sure, what's the event and when?"

        elif any(kw in text_lower for kw in ["am i free", "am i busy", "free at"]):
            time_part = text_lower.replace("am i free at", "").replace("am i busy at", "").replace("free at", "").strip()
            result = self._calendar.is_free_at(time_part)
            if result.get("error"):
                return result["error"]
            if result["is_free"]:
                return f"Yes, you're free at {result['time']}."
            else:
                events_str = ", ".join(e.get("summary", "Unknown") for e in result.get("events", []))
                return f"No, you have events at {result['time']}: {events_str}."

        return None

    def _detect_vision_command(self, text: str) -> str:
        """Detect camera vision commands. Returns base64 image data or None."""
        if not self._camera_vision or not self._camera_vision.is_available():
            return None

        cmd = text.lower().strip()
        vision_triggers = [
            "what do you see", "who is this", "read this",
            "analyze this", "how many people", "what is my expression",
            "look at this", "describe this", "what's in front",
            "camera", "webcam", "vision",
        ]

        for trigger in vision_triggers:
            if trigger in cmd:
                try:
                    base64_data = self._camera_vision.capture_frame()
                    if base64_data:
                        return base64_data
                except Exception as e:
                    logger.error(f"Vision capture error: {e}")
                return None

        return None

    def _detect_screen_command(self, text: str) -> str:
        """Detect screen reading commands. Returns base64 screenshot or None."""
        if not self._screen_reader or not self._screen_reader.is_available():
            return None

        cmd = text.lower().strip()
        screen_triggers = [
            "what's on my screen", "read my screen", "summarize this page",
            "help me with this", "what should i do here", "translate this",
            "my screen", "what do i see", "look at my screen",
        ]

        for trigger in screen_triggers:
            if trigger in cmd:
                try:
                    base64_data = self._screen_reader.capture_screen()
                    if base64_data:
                        return base64_data
                except Exception as e:
                    logger.error(f"Screen capture error: {e}")
                return None

        return None

    # ─── Voice Input/Output Handlers ─────────────────────────

    def _start_voice_input(self):
        """Start listening for voice input."""
        if not self._voice_input:
            if self._ui:
                self._ui.show_status_message("Voice input not available")
            return

        if self._voice_output and self._voice_output.is_speaking():
            # Wait for speech to finish
            if self._ui:
                self._ui.show_status_message("Waiting for SAGE to finish speaking...")
            return

        try:
            self._voice_input.start_listening()
            # Wait for transcription in a thread
            threading.Thread(
                target=self._wait_for_transcription,
                daemon=True,
                name="TranscriptionWaiter"
            ).start()
        except Exception as e:
            logger.error(f"Voice input start error: {e}")

    def _wait_for_transcription(self):
        """Wait for transcription result and process it."""
        if not self._voice_input:
            return

        text, confidence = self._voice_input.get_transcription(timeout=30)

        if text and confidence > 0.3:
            # Valid transcription
            if self._ui:
                self._ui.set_text_input(text)
                # Auto-send the transcribed text
                self._ui.after(100, lambda: self._handle_user_message(text))
        elif text and confidence <= 0.3:
            # Low confidence — ask to repeat
            if self._ui:
                self._ui.show_status_message("I didn't catch that clearly. Could you repeat it?")
            if self._voice_output:
                self._voice_output.speak("I didn't catch that. Could you say it again?")
        else:
            # No speech detected
            pass

        # Stop listening
        try:
            self._voice_input.stop_listening()
        except Exception:
            pass

    def _on_waveform_update(self, data: list):
        """Called by voice_input with live waveform data."""
        if self._ui:
            self._ui.update_waveform(data)

    def _on_voice_state_change(self, state: str):
        """Called when voice input state changes."""
        if self._ui:
            if state == "listening":
                self._ui.set_system_status("listening")
            elif state == "idle":
                self._ui.set_system_status("idle")

    def _on_speaking_state_change(self, is_speaking: bool):
        """Called when voice output starts/stops speaking."""
        if self._ui:
            if is_speaking:
                self._ui.set_system_status("speaking")
                # Pause microphone so SAGE doesn't hear itself
                self._pause_microphone()
                # Duck music
                if self._music:
                    self._music.duck_for_speech(True)
            else:
                # Only go back to idle if not listening
                if self._voice_input and not self._voice_input.is_listening():
                    self._ui.set_system_status("idle")
                # Resume microphone
                self._resume_microphone()
                # Restore music volume
                if self._music:
                    self._music.duck_for_speech(False)

    def _pause_microphone(self):
        """Pause microphone during speech."""
        if self._voice_input and not self._mic_paused:
            try:
                self._voice_input.stop_listening()
                self._mic_paused = True
            except Exception:
                pass

    def _resume_microphone(self):
        """Resume microphone after speech."""
        self._mic_paused = False

    def _on_brain_state_change(self, state: str):
        """Called when brain state changes."""
        if self._ui:
            if state == "thinking":
                self._ui.set_system_status("thinking")
            elif state == "idle":
                if self._voice_input and self._voice_input.is_listening():
                    self._ui.set_system_status("listening")
                else:
                    self._ui.set_system_status("idle")

    # ─── Settings & Quick Actions ────────────────────────────

    def _handle_settings(self, settings: dict):
        """Handle settings save from UI."""
        try:
            # Update user name
            if settings.get("user_name"):
                name = settings["user_name"].strip()
                if name:
                    self._config["general"]["user_name"] = name.lower()
                    if self._brain:
                        self._brain.set_user_name(name)

            # Update voice settings
            if "voice_speed" in settings:
                rate = f"+{int((settings['voice_speed'] - 1.0) * 100)}%"
                if self._voice_output:
                    self._voice_output.set_rate(rate)

            if "voice_pitch" in settings:
                pitch = f"+{int(settings['voice_pitch'])}Hz"
                if self._voice_output:
                    self._voice_output.set_pitch(pitch)

            # Update wake word
            if "wake_word" in settings:
                self._config["wake_word"]["enabled"] = settings["wake_word"]

            # Save config
            self._save_config()

            if self._ui:
                self._ui.show_status_message("Settings saved")

            logger.info("Settings updated")

        except Exception as e:
            logger.error(f"Settings save error: {e}")

    def _handle_quick_action(self, action: str):
        """Handle quick action button clicks."""
        try:
            if action == "search_web":
                self._ui.show_status_message("What would you like me to search for?")
            elif action == "screenshot":
                if self._pc_control:
                    result = self._pc_control.execute_command({
                        "action": "system", "target": self._pc_control._cmd_screenshot
                    })
                    if self._ui:
                        self._ui.show_status_message(result.get("message", "Screenshot taken"))
            elif action == "play_music":
                self._ui.show_status_message("What song would you like?")
                self._ui.set_text_input("Play ")
            elif action == "check_email":
                if self._email and self._email.is_available():
                    self._handle_user_message("Check my emails")
                else:
                    self._ui.show_status_message("Email not configured")
            elif action == "schedule":
                if self._calendar and self._calendar.is_available():
                    self._handle_user_message("What's my schedule today?")
                else:
                    self._ui.show_status_message("Calendar not configured")
            elif action == "screen_read":
                self._ui.show_status_message("Scanning your screen...")
                self._handle_user_message("What's on my screen?")
            elif action == "camera_vision":
                if self._camera_vision and self._camera_vision.is_available():
                    self._ui.show_status_message("Activating visual sensors...")
                    self._handle_user_message("What do you see?")
                else:
                    self._ui.show_status_message("Camera not available")
            elif action == "clear_memory":
                if self._memory:
                    self._memory.wipe_everything()
                    self._ui.show_status_message("Memory cleared")
            elif action == "reregister_face":
                if self._face_rec:
                    self._face_rec.unregister_face()
                    self._face_rec.register_face(
                        user_name=self._config.get("general", {}).get("user_name", "User")
                    )
            elif action.startswith("music_"):
                if self._music:
                    if action == "music_prev":
                        self._music.previous_song()
                    elif action == "music_pause":
                        self._music.pause()
                    elif action == "music_resume":
                        self._music.resume_play()
                    elif action == "music_stop":
                        self._music.stop()
                    elif action == "music_next":
                        self._music.next_song()

        except Exception as e:
            logger.error(f"Quick action error ({action}): {e}")

    def _stop_current_action(self):
        """Stop the current action (stop listening or stop speaking)."""
        if self._voice_input:
            self._voice_input.stop_listening()
        if self._voice_output:
            self._voice_output.stop()
        if self._music:
            self._music.stop()
        if self._ui:
            self._ui.set_system_status("idle")

    # ─── Background Tasks ────────────────────────────────────

    def _start_background_tasks(self):
        """Start all background threads."""
        # Calendar alert checker
        if self._calendar and self._calendar.is_available():
            try:
                self._calendar.start_alert_checker(self._on_calendar_alert)
            except Exception as e:
                logger.error(f"Calendar alert checker error: {e}")

        # Stats update thread
        self._stats_thread = threading.Thread(
            target=self._stats_update_loop,
            daemon=True,
            name="StatsUpdater"
        )
        self._stats_thread.start()

    def _on_calendar_alert(self, event: dict):
        """Called when a calendar event is about to start."""
        summary = event.get("summary", "Event")
        start = event.get("start")
        time_str = start.strftime("%I:%M %p") if start else ""

        message = f"Reminder: {summary} starts at {time_str}."
        logger.info(f"Calendar alert: {message}")

        if self._ui:
            self._ui.show_status_message(f"Upcoming: {summary} at {time_str}")
        if self._voice_output:
            self._voice_output.speak(message, priority=True)

    def _stats_update_loop(self):
        """Background thread that updates system stats every 5 seconds."""
        while self._running:
            try:
                if not self._ui:
                    time.sleep(5)
                    continue

                # Time and date
                now = datetime.now()
                self._ui.update_stats(
                    time=now.strftime("%I:%M %p"),
                    date=now.strftime("%b %d, %Y"),
                )

                # CPU and RAM (using psutil if available)
                try:
                    import psutil
                    cpu = psutil.cpu_percent(interval=0.1)
                    ram = psutil.virtual_memory().percent
                    self._ui.update_stats(cpu=f"{cpu:.0f}%", ram=f"{ram:.0f}%")
                except ImportError:
                    self._ui.update_stats(cpu="N/A", ram="N/A")

                # Memory count
                if self._memory:
                    self._ui.update_stats(memory=f"{self._memory.get_fact_count()} facts")

                # Email count
                if self._email and self._email.is_available():
                    try:
                        unread = self._email.get_unread_count()
                        self._ui.update_stats(emails=f"{unread} unread" if unread >= 0 else "N/A")
                    except Exception:
                        pass

                # Next event
                if self._calendar and self._calendar.is_available():
                    try:
                        event = self._calendar.get_next_event()
                        if event:
                            start = event.get("start")
                            time_str = start.strftime("%I:%M %p") if start else ""
                            self._ui.update_stats(
                                next_event=f"{event.get('summary', '')} at {time_str}"
                            )
                        else:
                            self._ui.update_stats(next_event="No upcoming events")
                    except Exception:
                        pass

                # Music EQ update
                if self._music and self._music.get_state() == "playing":
                    song = self._music.get_current_song()
                    import random
                    wave = [self._music._volume * random.uniform(0.3, 1.0) for _ in range(32)]
                    self._ui.update_music_status(
                        song=song.get("title", ""),
                        artist=song.get("channel", ""),
                        playing=True,
                        waveform_data=wave,
                    )

            except Exception as e:
                logger.error(f"Stats update error: {e}")

            time.sleep(5)

    # ─── Config ──────────────────────────────────────────────

    def _save_config(self):
        """Save current config to file."""
        try:
            os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
            with open(CONFIG_PATH, "w") as f:
                json.dump(self._config, f, indent=4)
            logger.info("Config saved")
        except Exception as e:
            logger.error(f"Config save error: {e}")

    # ─── Main Run ────────────────────────────────────────────

    def run(self):
        """Start SAGE — main entry point."""
        self._running = True

        # Initialize everything
        self.initialize()

        # Start background tasks
        self._start_background_tasks()

        # Run startup sequence
        self.startup_sequence()

        # Start UI
        logger.info("Starting SAGE UI...")
        try:
            self._ui.run()
        except Exception as e:
            logger.error(f"UI runtime error: {e}")
            logger.error(traceback.format_exc())
        finally:
            self.shutdown()

    def shutdown(self):
        """Gracefully shut down all systems."""
        print("\n  [SAGE] Shutting down all systems...")
        self._running = False

        # Stop voice input
        if self._voice_input:
            try:
                self._voice_input.cleanup()
            except Exception:
                pass

        # Stop voice output
        if self._voice_output:
            try:
                self._voice_output.cleanup()
            except Exception:
                pass

        # Stop music
        if self._music:
            try:
                self._music.cleanup()
            except Exception:
                pass

        # Stop calendar alerts
        if self._calendar:
            try:
                self._calendar.cleanup()
            except Exception:
                pass

        # Save memory
        if self._memory:
            try:
                self._memory.cleanup()
            except Exception:
                pass

        # Save brain
        if self._brain:
            try:
                self._brain.cleanup()
            except Exception:
                pass

        # Save face rec
        if self._face_rec:
            try:
                self._face_rec.cleanup()
            except Exception:
                pass

        # Save camera
        if self._camera_vision:
            try:
                self._camera_vision.cleanup()
            except Exception:
                pass

        # Save screen reader
        if self._screen_reader:
            try:
                self._screen_reader.cleanup()
            except Exception:
                pass

        # Save config
        self._save_config()

        print("  [SAGE] All systems offline. Goodbye, sir.\n")
        logger.info("SAGE shut down complete")


# ─── Entry Point ────────────────────────────────────────────
def main():
    """Main entry point — with crash recovery."""
    config = load_config()
    auto_restart = config.get("general", {}).get("auto_restart_on_crash", True)

    while True:
        try:
            sage = SAGEEngine()
            sage.run()
            break  # Normal exit

        except KeyboardInterrupt:
            print("\n  [SAGE] Interrupted by user.")
            break

        except Exception as e:
            logger.error(f"SAGE crashed: {e}")
            logger.error(traceback.format_exc())
            print(f"\n  [SAGE] CRASH: {e}")

            if auto_restart:
                print("  [SAGE] Auto-restarting in 5 seconds...")
                time.sleep(5)
            else:
                print("  [SAGE] Auto-restart is disabled. Exiting.")
                break


if __name__ == "__main__":
    main()

"""
SAGE 2.0 — Modern UI (CustomTkinter)
======================================
Clean, professional dark interface.

Layout:
  LEFT:   Sidebar with SAGE branding, status, quick actions
  CENTER: Chat area with message bubbles + input bar
  RIGHT:  System info panel

Design principles:
  - Clean typography (Segoe UI)
  - Rounded message bubbles
  - Distinct user/SAGE colors
  - Subtle purple accent
  - No gimmicks — professional
"""

import os
import sys
import time
import threading
import logging
from datetime import datetime
from typing import Callable, Optional

import customtkinter as ctk

logger = logging.getLogger("sage.ui")

# ─── Colors ──────────────────────────────────────────────────
BG_MAIN = "#13131f"
BG_PANEL = "#1a1a2e"
BG_SIDEBAR = "#16162b"
BG_INPUT = "#1e1e35"
BG_USER_MSG = "#2563eb"
BG_SAGE_MSG = "#1e1e35"
ACCENT = "#7c3aed"
ACCENT_HOVER = "#6d28d9"
TEXT_PRIMARY = "#f1f5f9"
TEXT_SECONDARY = "#94a3b8"
TEXT_DIM = "#64748b"
USER_TEXT = "#ffffff"
SAGE_TEXT = "#e2e8f0"
STATUS_IDLE = "#64748b"
STATUS_LISTENING = "#22c55e"
STATUS_THINKING = "#f59e0b"
STATUS_SPEAKING = "#3b82f6"
STATUS_ERROR = "#ef4444"

WINDOW_WIDTH = 1150
WINDOW_HEIGHT = 720
MIN_WIDTH = 900
MIN_HEIGHT = 550


class SAGEUI:
    """Modern clean SAGE UI."""

    def __init__(self, config: dict = None):
        self._config = config or {}
        self._width = self._config.get("ui", {}).get("window_width", WINDOW_WIDTH)
        self._height = self._config.get("ui", {}).get("window_height", WINDOW_HEIGHT)

        # Callbacks
        self._on_message = None
        self._on_voice_input = None
        self._on_stop = None
        self._on_settings = None
        self._on_quick_action = None

        # State
        self._system_status = "idle"
        self._music_playing = False
        self._current_song = ""
        self._music_artist = ""
        self._streaming_response = False
        self._settings_open = False
        self._welcome_visible = True

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._root = ctk.CTk()
        self._root.title("SAGE 2.0 — Personal AI Assistant")
        self._root.geometry(f"{self._width}x{self._height}")
        self._root.minsize(MIN_WIDTH, MIN_HEIGHT)
        self._root.configure(fg_color=BG_MAIN)

        self._center_window()
        self._build_ui()
        self._bind_events()

        logger.info("SAGE UI initialized")

    def _center_window(self):
        try:
            sw = self._root.winfo_screenwidth()
            sh = self._root.winfo_screenheight()
            x = (sw - self._width) // 2
            y = (sh - self._height) // 2
            self._root.geometry(f"{self._width}x{self._height}+{x}+{y}")
        except Exception:
            pass

    # ─── Build UI ─────────────────────────────────────────────

    def _build_ui(self):
        root = self._root

        # Top bar
        self._build_top_bar()

        # Main frame
        main = ctk.CTkFrame(root, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=0, pady=0)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=0, minsize=220)
        main.grid_columnconfigure(1, weight=1)
        main.grid_columnconfigure(2, weight=0, minsize=220)

        self._build_sidebar(main)
        self._build_center(main)
        self._build_right_panel(main)

        # Music bar (hidden initially)
        self._music_bar = self._build_music_bar(root)

        # Settings panel (hidden)
        self._settings_panel = self._build_settings_panel(root)

    def _build_top_bar(self):
        """Top bar with branding and status."""
        bar = ctk.CTkFrame(self._root, fg_color=BG_PANEL, height=50)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        # SAGE logo
        ctk.CTkLabel(
            bar, text="S", font=("Segoe UI", 20, "bold"),
            text_color="#fff", fg_color=ACCENT, corner_radius=10,
            width=36, height=36
        ).pack(side="left", padx=16, pady=7)

        ctk.CTkLabel(
            bar, text="SAGE 2.0", font=("Segoe UI", 16, "bold"),
            text_color=TEXT_PRIMARY
        ).pack(side="left", padx=(10, 0), pady=10)

        # Separator
        ctk.CTkLabel(
            bar, text="|", font=("Segoe UI", 14),
            text_color=TEXT_DIM
        ).pack(side="left", padx=12, pady=10)

        # Status dot + text
        self._status_dot = ctk.CTkLabel(
            bar, text="●", font=("Segoe UI", 10),
            text_color=STATUS_IDLE
        )
        self._status_dot.pack(side="left", padx=(0, 4), pady=16)

        self._status_text = ctk.CTkLabel(
            bar, text="Idle", font=("Segoe UI", 10),
            text_color=TEXT_SECONDARY
        )
        self._status_text.pack(side="left", padx=(0, 0), pady=16)

        # Spacer
        ctk.CTkLabel(bar, text="", fg_color="transparent").pack(
            side="left", fill="x", expand=True)

        # Subtitle
        ctk.CTkLabel(
            bar, text="Personal AI Assistant", font=("Segoe UI", 9),
            text_color=TEXT_DIM
        ).pack(side="right", padx=(0, 16), pady=16)

        # Window controls
        for txt, cmd, bg, hover in [
            ("─", self._root.iconify, "#2a2a40", "#3a3a5a"),
            ("✕", self._on_close, "#3e1a1a", "#5a2a2a"),
        ]:
            ctk.CTkButton(
                bar, text=txt, width=38, height=38,
                font=("Segoe UI", 12), fg_color=bg,
                hover_color=hover, text_color="#ccc",
                corner_radius=8, command=cmd
            ).pack(side="right", padx=3, pady=6)

    def _build_sidebar(self, parent):
        """Left sidebar — branding, status, quick actions."""
        panel = ctk.CTkScrollableFrame(
            parent, fg_color=BG_SIDEBAR, corner_radius=0,
            scrollbar_button_color=TEXT_DIM,
            scrollbar_button_hover_color=ACCENT
        )
        panel.grid(row=0, column=0, sticky="nsew")

        # ── Avatar ──
        self._avatar_canvas = ctk.CTkCanvas(
            panel, width=90, height=90, bg=BG_SIDEBAR,
            highlightthickness=0
        )
        self._avatar_canvas.pack(pady=(24, 8))
        self._draw_avatar()

        ctk.CTkLabel(
            panel, text="SAGE", font=("Segoe UI", 18, "bold"),
            text_color=TEXT_PRIMARY
        ).pack(pady=(0, 2))

        self._sidebar_status = ctk.CTkLabel(
            panel, text="● Online", font=("Segoe UI", 10),
            text_color=STATUS_LISTENING
        )
        self._sidebar_status.pack(pady=(0, 20))

        # ── Quick Actions ──
        ctk.CTkLabel(
            panel, text="QUICK ACTIONS", font=("Segoe UI", 8, "bold"),
            text_color=TEXT_DIM
        ).pack(anchor="w", padx=16, pady=(0, 6))

        actions = [
            ("🔍  Search Web", "search_web"),
            ("🌤️  Weather", "weather"),
            ("📸  Screenshot", "screenshot"),
            ("🎵  Play Music", "play_music"),
            ("📧  Check Email", "check_email"),
            ("📅  Schedule", "schedule"),
            ("👁️  Screen Read", "screen_read"),
            ("📷  Camera Vision", "camera_vision"),
            ("💻  Open Terminal", "open_terminal"),
            ("📁  Open Downloads", "open_downloads"),
            ("🔒  Lock PC", "lock_pc"),
            ("📋  Clipboard Info", "clipboard_info"),
            ("🗑️  Empty Recycle Bin", "empty_recycle"),
            ("⚡  Task Manager", "task_manager"),
        ]

        for text, aid in actions:
            btn = ctk.CTkButton(
                panel, text=text, font=("Segoe UI", 10),
                height=28, corner_radius=6,
                fg_color="transparent", hover_color="#252550",
                text_color=TEXT_SECONDARY, anchor="w",
                command=lambda a=aid: self._dispatch_quick_action(a)
            )
            btn.pack(fill="x", padx=10, pady=1)

        # ── Spacer ──
        ctk.CTkLabel(panel, text="").pack(fill="x", expand=True)

        # ── Settings ──
        ctk.CTkButton(
            panel, text="⚙  Settings", font=("Segoe UI", 11, "bold"),
            height=34, corner_radius=8,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color="#fff",
            command=self._toggle_settings
        ).pack(fill="x", padx=12, pady=12)

    def _draw_avatar(self):
        """Clean circular avatar."""
        canvas = self._avatar_canvas
        cx, cy, r = 45, 45, 35
        canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=ACCENT, outline="")
        canvas.create_text(cx, cy, text="S", font=("Segoe UI", 28, "bold"), fill="#fff")

    def _build_center(self, parent):
        """Center panel — chat + input."""
        panel = ctk.CTkFrame(parent, fg_color=BG_MAIN, corner_radius=0)
        panel.grid(row=0, column=1, sticky="nsew")
        panel.grid_rowconfigure(1, weight=1)

        # Welcome area
        self._welcome_frame = ctk.CTkFrame(panel, fg_color="transparent")
        self._welcome_frame.pack(fill="both", expand=True, padx=40, pady=(80, 20))

        ctk.CTkLabel(
            self._welcome_frame, text="How can I help you today?",
            font=("Segoe UI", 24, "bold"), text_color=TEXT_PRIMARY
        ).pack(pady=(0, 8))

        ctk.CTkLabel(
            self._welcome_frame,
            text="Type a message, click the mic to speak, or use a quick action.",
            font=("Segoe UI", 11), text_color=TEXT_DIM
        ).pack(pady=(0, 16))

        # Quick suggestion chips
        suggestions = [
            "Tell me a joke", "What's the weather?",
            "Open Chrome", "What time is it?"
        ]
        chip_frame = ctk.CTkFrame(self._welcome_frame, fg_color="transparent")
        chip_frame.pack()

        for s in suggestions:
            chip = ctk.CTkButton(
                chip_frame, text=s, font=("Segoe UI", 10),
                height=28, corner_radius=14,
                fg_color=BG_INPUT, hover_color="#2a2a50",
                text_color=TEXT_SECONDARY,
                command=lambda msg=s: self._send_suggestion(msg)
            )
            chip.pack(side="left", padx=4)

        # Chat area (hidden until first message)
        self._chat_frame = ctk.CTkFrame(panel, fg_color="transparent")
        # Don't pack yet — shown on first message

        self._chat_log = ctk.CTkTextbox(
            self._chat_frame, font=("Segoe UI", 12),
            text_color=TEXT_PRIMARY, fg_color="transparent",
            border_width=0, wrap="word", state="disabled"
        )
        self._chat_log.pack(fill="both", expand=True, padx=4, pady=4)

        # Input bar
        input_bar = ctk.CTkFrame(panel, fg_color=BG_INPUT, corner_radius=14)
        input_bar.pack(fill="x", padx=16, pady=(0, 14))

        self._text_input = ctk.CTkEntry(
            input_bar, placeholder_text="Type a message or press 🎤 to speak...",
            font=("Segoe UI", 12), height=44, corner_radius=12,
            border_width=0, fg_color="transparent"
        )
        self._text_input.pack(side="left", fill="x", expand=True, padx=(10, 4), pady=4)

        # Send button
        ctk.CTkButton(
            input_bar, text="Send", width=60, height=36,
            font=("Segoe UI", 11, "bold"), fg_color=ACCENT,
            hover_color=ACCENT_HOVER, text_color="#fff",
            corner_radius=10, command=self._send_text_message
        ).pack(side="right", padx=(2, 4), pady=4)

        # Mic button
        self._mic_btn = ctk.CTkButton(
            input_bar, text="🎤", width=38, height=38,
            font=("Segoe UI", 16), fg_color="#252545",
            hover_color="#353565", text_color="#ccc",
            corner_radius=10, command=self._on_mic_click
        )
        self._mic_btn.pack(side="right", padx=2, pady=3)

        # Stop button
        self._stop_btn = ctk.CTkButton(
            input_bar, text="■", width=38, height=38,
            font=("Segoe UI", 14), fg_color="#3e1a1a",
            hover_color="#5a2a2a", text_color="#f88",
            corner_radius=10, command=self._on_stop_click
        )
        self._stop_btn.pack(side="right", padx=2, pady=3)

    def _build_right_panel(self, parent):
        """Right panel — system info."""
        panel = ctk.CTkScrollableFrame(
            parent, fg_color=BG_SIDEBAR, corner_radius=0,
            scrollbar_button_color=TEXT_DIM,
            scrollbar_button_hover_color=ACCENT
        )
        panel.grid(row=0, column=2, sticky="nsew")

        # ── Active Systems ──
        ctk.CTkLabel(
            panel, text="ACTIVE SYSTEMS", font=("Segoe UI", 8, "bold"),
            text_color=TEXT_DIM
        ).pack(anchor="w", padx=16, pady=(16, 6))

        self._system_checks = {}
        systems = [
            ("voice", "Voice Input"), ("brain", "AI Brain"),
            ("memory", "Memory"), ("search", "Web Search"),
            ("pc", "PC Control"), ("music", "Music"),
            ("email", "Email"), ("calendar", "Calendar"),
            ("vision", "Camera"), ("screen", "Screen Reader"),
        ]
        for key, label in systems:
            row = ctk.CTkFrame(panel, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=1)
            ctk.CTkLabel(
                row, text="●", font=("Segoe UI", 8),
                text_color="#333355", width=12
            ).pack(side="left")
            ctk.CTkLabel(
                row, text=label, font=("Segoe UI", 9),
                text_color=TEXT_SECONDARY
            ).pack(side="left", padx=(4, 0), fill="x", expand=True)
            self._system_checks[key] = row

        # ── System Info ──
        ctk.CTkLabel(
            panel, text="SYSTEM INFO", font=("Segoe UI", 8, "bold"),
            text_color=TEXT_DIM
        ).pack(anchor="w", padx=16, pady=(16, 6))

        self._stats = {}
        for key, label in [
            ("time", "Time"), ("date", "Date"),
            ("cpu", "CPU"), ("ram", "RAM"),
            ("disk", "Disk"), ("memory", "Facts"),
        ]:
            row = ctk.CTkFrame(panel, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=1)
            ctk.CTkLabel(
                row, text=label, font=("Segoe UI", 9),
                text_color=TEXT_DIM, width=45, anchor="w"
            ).pack(side="left")
            val = ctk.CTkLabel(
                row, text="—", font=("Segoe UI", 9),
                text_color=TEXT_PRIMARY, anchor="w"
            )
            val.pack(side="left", fill="x", expand=True)
            self._stats[key] = val

        # ── Music ──
        ctk.CTkLabel(
            panel, text="MUSIC", font=("Segoe UI", 8, "bold"),
            text_color=TEXT_DIM
        ).pack(anchor="w", padx=16, pady=(16, 6))

        self._music_status = ctk.CTkLabel(
            panel, text="Not playing", font=("Segoe UI", 9),
            text_color=TEXT_DIM
        )
        self._music_status.pack(anchor="w", padx=16, pady=(0, 16))

    def _build_music_bar(self, parent):
        """Music player bar."""
        bar = ctk.CTkFrame(parent, fg_color="#12122a", corner_radius=0, height=52)

        self._music_song_label = ctk.CTkLabel(
            bar, text="", font=("Segoe UI", 10),
            text_color="#7c8aff", anchor="w"
        )
        self._music_song_label.pack(side="left", padx=16, fill="x", expand=True)

        for txt, cmd in [("⏮", "music_prev"), ("⏸", "music_pause"),
                          ("⏭", "music_next"), ("⏹", "music_stop")]:
            ctk.CTkButton(
                bar, text=txt, width=30, height=30,
                font=("Segoe UI", 11), fg_color="#1a1a35",
                hover_color="#2a2a55", text_color="#7c8aff",
                corner_radius=6,
                command=lambda a=cmd: self._dispatch_quick_action(a)
            ).pack(side="right", padx=2, pady=10)

        ctk.CTkButton(
            bar, text="✕", width=24, height=24,
            font=("Segoe UI", 9), fg_color="transparent",
            hover_color="#2a2a35", text_color="#888",
            corner_radius=4, command=lambda: bar.pack_forget()
        ).pack(side="right", padx=(8, 4), pady=14)

        return bar

    def _build_settings_panel(self, parent):
        """Settings panel."""
        panel = ctk.CTkFrame(parent, fg_color=BG_PANEL, corner_radius=0)

        ctk.CTkLabel(
            panel, text="Settings", font=("Segoe UI", 16, "bold"),
            text_color=TEXT_PRIMARY
        ).pack(anchor="w", padx=20, pady=(20, 4))

        ctk.CTkLabel(
            panel, text="Configure SAGE preferences", font=("Segoe UI", 9),
            text_color=TEXT_DIM
        ).pack(anchor="w", padx=20, pady=(0, 16))

        # Name
        ctk.CTkLabel(
            panel, text="Your Name", font=("Segoe UI", 10),
            text_color=TEXT_SECONDARY
        ).pack(anchor="w", padx=20, pady=(0, 2))
        self._settings_name = ctk.CTkEntry(
            panel, placeholder_text="Name", font=("Segoe UI", 11),
            height=32, corner_radius=6
        )
        self._settings_name.pack(fill="x", padx=20, pady=2)

        # City
        ctk.CTkLabel(
            panel, text="City (for weather)", font=("Segoe UI", 10),
            text_color=TEXT_SECONDARY
        ).pack(anchor="w", padx=20, pady=(10, 2))
        self._settings_city = ctk.CTkEntry(
            panel, placeholder_text="City", font=("Segoe UI", 11),
            height=32, corner_radius=6
        )
        self._settings_city.pack(fill="x", padx=20, pady=2)

        # Voice speed
        ctk.CTkLabel(
            panel, text="Voice Speed", font=("Segoe UI", 10),
            text_color=TEXT_SECONDARY
        ).pack(anchor="w", padx=20, pady=(10, 2))
        self._settings_speed = ctk.CTkSlider(
            panel, from_=0.5, to=2.0, number_of_steps=15,
            fg_color="#333355", progress_color=ACCENT
        )
        self._settings_speed.set(1.0)
        self._settings_speed.pack(fill="x", padx=20, pady=2)

        # Voice selection
        ctk.CTkLabel(
            panel, text="Voice", font=("Segoe UI", 10),
            text_color=TEXT_SECONDARY
        ).pack(anchor="w", padx=20, pady=(10, 2))
        self._settings_voice_var = ctk.StringVar(value="en-US-AndrewNeural")
        voice_options = ["en-US-AndrewNeural", "en-US-BrianNeural",
                         "en-US-ChristopherNeural", "en-US-EricNeural",
                         "en-US-JennyNeural", "en-US-MichelleNeural"]
        self._settings_voice = ctk.CTkOptionMenu(
            panel, values=voice_options,
            variable=self._settings_voice_var,
            font=("Segoe UI", 11), height=32, corner_radius=6,
            fg_color="#333355", button_color=ACCENT
        )
        self._settings_voice.pack(fill="x", padx=20, pady=2)

        # Wake word
        self._settings_wake = ctk.CTkSwitch(
            panel, text='Wake Word ("Hey SAGE")', font=("Segoe UI", 10),
            text_color=TEXT_SECONDARY, fg_color="#333355",
            progress_color=ACCENT
        )
        self._settings_wake.pack(anchor="w", padx=20, pady=(10, 0))

        # Buttons
        ctk.CTkButton(
            panel, text="Save Settings", font=("Segoe UI", 11, "bold"),
            height=36, corner_radius=8,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color="#fff",
            command=self._save_settings
        ).pack(fill="x", padx=20, pady=(20, 8))

        ctk.CTkButton(
            panel, text="Close", font=("Segoe UI", 10),
            height=30, corner_radius=6,
            fg_color="transparent", hover_color="#252550",
            text_color=TEXT_SECONDARY,
            command=self._toggle_settings
        ).pack(fill="x", padx=20, pady=(0, 20))

        return panel

    # ─── Events ──────────────────────────────────────────────

    def _bind_events(self):
        self._text_input.bind("<Return>", lambda e: self._send_text_message())

    def _send_text_message(self):
        text = self._text_input.get().strip()
        if text and self._on_message:
            self._text_input.delete(0, "end")
            self._on_message(text)

    def _send_suggestion(self, msg):
        """Send a suggestion chip message."""
        self._text_input.delete(0, "end")
        self._text_input.insert(0, msg)
        self._on_message(msg)

    def _on_mic_click(self):
        if self._on_voice_input:
            self._on_voice_input()

    def _on_stop_click(self):
        if self._on_stop:
            self._on_stop()

    def _toggle_settings(self):
        self._settings_open = not self._settings_open
        if self._settings_open:
            self._settings_panel.place(relx=1.0, rely=0, relheight=1.0, anchor="ne")
        else:
            self._settings_panel.place_forget()

    def _save_settings(self):
        settings = {}
        name = self._settings_name.get().strip()
        if name:
            settings["user_name"] = name
        city = self._settings_city.get().strip()
        if city:
            settings["user_city"] = city
        speed = self._settings_speed.get()
        if speed:
            settings["voice_speed"] = speed
        voice = self._settings_voice_var.get()
        if voice:
            settings["voice"] = voice
        if self._settings_wake:
            settings["wake_word"] = self._settings_wake.get() == 1
        if self._on_settings:
            self._on_settings(settings)
        self._toggle_settings()

    def _dispatch_quick_action(self, action):
        """Route quick action to callback."""
        if self._on_quick_action:
            self._on_quick_action(action)

    def _on_close(self):
        self._root.destroy()

    # ─── Public API ──────────────────────────────────────────

    def set_callbacks(self, on_message=None, on_voice_input=None,
                      on_stop=None, on_settings=None, on_quick_action=None):
        self._on_message = on_message
        self._on_voice_input = on_voice_input
        self._on_stop = on_stop
        self._on_settings = on_settings
        self._on_quick_action = on_quick_action

    def add_message(self, role: str, text: str, stream: bool = False):
        """Add message to chat. Thread-safe."""
        def _do():
            try:
                # Show chat frame on first message
                if self._welcome_visible:
                    self._welcome_frame.pack_forget()
                    self._chat_frame.pack(fill="both", expand=True, padx=8, pady=8)
                    self._welcome_visible = False

                self._chat_log.configure(state="normal")

                if role == "user":
                    self._chat_log.insert("end", f"You: {text}\n\n", "user_msg")
                else:
                    self._chat_log.insert("end", f"SAGE: {text}\n\n", "sage_msg")

                self._chat_log.configure(state="disabled")
                self._chat_log.see("end")
            except Exception:
                pass

        try:
            self._root.after(0, _do)
        except Exception:
            pass

    def set_system_status(self, status: str):
        """Update status. Thread-safe."""
        def _do():
            try:
                self._system_status = status
                colors = {
                    "idle": (STATUS_IDLE, "Idle"),
                    "listening": (STATUS_LISTENING, "Listening"),
                    "thinking": (STATUS_THINKING, "Thinking"),
                    "speaking": (STATUS_SPEAKING, "Speaking"),
                    "error": (STATUS_ERROR, "Error"),
                }
                color, label = colors.get(status, (STATUS_IDLE, "Idle"))
                self._status_dot.configure(text_color=color)
                self._status_text.configure(text=label, text_color=color)
                self._sidebar_status.configure(text=f"● {label}", text_color=color)

                # Mic button color
                if status == "listening":
                    self._mic_btn.configure(fg_color="#1a3a1a", text_color="#4ade80")
                elif status == "speaking":
                    self._mic_btn.configure(fg_color="#1a1a3a", text_color="#3b82f6")
                else:
                    self._mic_btn.configure(fg_color="#252545", text_color="#ccc")
            except Exception:
                pass

        try:
            self._root.after(0, _do)
        except Exception:
            pass

    def update_stats(self, **kwargs):
        """Thread-safe stats update."""
        def _do():
            for k, v in kwargs.items():
                if k in self._stats:
                    try:
                        self._stats[k].configure(text=str(v))
                    except Exception:
                        pass
        try:
            self._root.after(0, _do)
        except Exception:
            pass

    def update_system_indicator(self, key: str, active: bool):
        """Thread-safe system indicator update."""
        def _do():
            if key in self._system_checks:
                try:
                    row = self._system_checks[key]
                    dot = row.winfo_children()[0]
                    dot.configure(text_color=STATUS_LISTENING if active else "#333355")
                except Exception:
                    pass
        try:
            self._root.after(0, _do)
        except Exception:
            pass

    def update_waveform(self, data: list):
        pass  # Not used in this UI

    def update_music_status(self, song="", artist="", playing=False, waveform_data=None):
        """Thread-safe music status update."""
        def _do():
            try:
                self._music_playing = playing
                self._current_song = song
                self._music_artist = artist
                if playing and song:
                    self._music_song_label.configure(text=f"♪ {song} — {artist}")
                    self._music_bar.pack(fill="x", side="bottom")
                else:
                    self._music_song_label.configure(text="")
                    self._music_bar.pack_forget()
            except Exception:
                pass
        try:
            self._root.after(0, _do)
        except Exception:
            pass

    def show_status_message(self, message: str, duration=3.0):
        """Thread-safe status message."""
        def _do():
            try:
                if self._welcome_visible:
                    self._welcome_frame.pack_forget()
                    self._chat_frame.pack(fill="both", expand=True, padx=8, pady=8)
                    self._welcome_visible = False
                self._chat_log.configure(state="normal")
                self._chat_log.insert("end", f"  ⚙ {message}\n\n")
                self._chat_log.configure(state="disabled")
                self._chat_log.see("end")
            except Exception:
                pass
        try:
            self._root.after(0, _do)
        except Exception:
            pass

    def set_text_input(self, text: str):
        self._text_input.delete(0, "end")
        self._text_input.insert(0, text)

    def get_text_input(self) -> str:
        return self._text_input.get()

    def run(self):
        logger.info("Starting SAGE UI main loop")
        self._root.mainloop()

    def after(self, delay_ms: int, callback):
        self._root.after(delay_ms, callback)

    def quit(self):
        self._root.quit()
        self._root.destroy()

    @property
    def root(self):
        return self._root

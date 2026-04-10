"""
SAGE 2.0 — Music Player Module
===============================
Streams music from YouTube using yt-dlp + pygame.

Features:
  - YouTube search and streaming (no full download)
  - Play / pause / resume / stop / next / previous
  - Repeat / shuffle / volume control
  - Playlist system saved to JSON
  - Auto-duck when SAGE speaks
  - Song metadata (title, artist, duration)
  - Fallback to next result on stream failure
  - Runs entirely in background threads
"""

import os
import json
import re
import threading
import time
import logging
from typing import List, Optional, Callable

import pygame

try:
    import yt_dlp
    _ytdlp_available = True
except ImportError:
    _ytdlp_available = False

logger = logging.getLogger("sage.music")

# ─── Constants ───────────────────────────────────────────────
PLAYLISTS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "memory", "playlists.json"
)
MAX_QUEUE_SIZE = 20
SEARCH_RESULTS_COUNT = 5


class MusicPlayer:
    """
    Music player that streams from YouTube.
    
    Usage:
        mp = MusicPlayer()
        mp.set_status_callback(lambda s: print(s))  # "playing", "paused", "stopped"
        mp.set_metadata_callback(lambda m: print(m))  # Song info for UI
        mp.play_song("lofi hip hop")
        mp.pause()
        mp.resume_play()
        mp.stop()
    """

    def __init__(self):
        """Initialize the music player."""
        # Pygame mixer channel for music
        self._music_channel = None
        self._pygame_initialized = False
        self._original_volume = 1.0

        # Playback state
        self._state = "stopped"  # stopped, playing, paused
        self._current_song = {}
        self._queue: List[dict] = []
        self._queue_index = 0
        self._repeat = False
        self._shuffle = False
        self._volume = 0.7

        # Callbacks
        self._status_callback = None       # "playing", "paused", "stopped"
        self._metadata_callback = None     # Song metadata dict
        self._waveform_callback = None     # For equalizer animation

        # Thread control
        self._stop_event = threading.Event()
        self._play_thread = None
        self._lock = threading.Lock()

        # Playlists
        self._playlists = {}
        self._current_playlist = None
        self._load_playlists()

        # Initialize pygame mixer
        self._init_pygame()

        logger.info("MusicPlayer initialized")

    def _init_pygame(self):
        """Initialize pygame mixer for music streaming."""
        try:
            if not pygame.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=4096)
                self._pygame_initialized = True
                logger.info("Pygame mixer initialized for music")
        except Exception as e:
            logger.error(f"Pygame mixer init error: {e}")

    def _get_music_channel(self):
        """Get or create the dedicated music channel."""
        if self._music_channel is None and self._pygame_initialized:
            try:
                self._music_channel = pygame.mixer.Channel(1)  # Channel 1 reserved for music
            except Exception:
                pass
        return self._music_channel

    # ─── Playlists ───────────────────────────────────────────

    def _load_playlists(self):
        """Load playlists from JSON file."""
        try:
            if os.path.exists(PLAYLISTS_PATH):
                with open(PLAYLISTS_PATH, "r") as f:
                    data = json.load(f)
                self._playlists = data.get("playlists", {})
                logger.info(f"Loaded {len(self._playlists)} playlists")
            else:
                self._playlists = {}
        except Exception as e:
            logger.error(f"Error loading playlists: {e}")
            self._playlists = {}

    def _save_playlists(self):
        """Save playlists to JSON file."""
        try:
            os.makedirs(os.path.dirname(PLAYLISTS_PATH), exist_ok=True)
            with open(PLAYLISTS_PATH, "w") as f:
                json.dump({"playlists": self._playlists}, f, indent=4)
        except Exception as e:
            logger.error(f"Error saving playlists: {e}")

    def create_playlist(self, name: str):
        """Create a new empty playlist."""
        self._playlists[name] = []
        self._save_playlists()
        logger.info(f"Created playlist: {name}")

    def add_to_playlist(self, playlist_name: str, song: dict):
        """Add a song to a playlist."""
        if playlist_name not in self._playlists:
            self._playlists[playlist_name] = []
        self._playlists[playlist_name].append(song)
        self._save_playlists()

    def get_playlists(self) -> dict:
        """Get all playlists."""
        return self._playlists

    def load_playlist(self, name: str) -> bool:
        """Load a playlist into the current queue."""
        if name in self._playlists and self._playlists[name]:
            self._queue = list(self._playlists[name])
            self._current_playlist = name
            self._queue_index = 0
            logger.info(f"Loaded playlist: {name}")
            return True
        return False

    # ─── Search ──────────────────────────────────────────────

    def search_youtube(self, query: str) -> List[dict]:
        """
        Search YouTube for videos using yt-dlp.
        
        Returns:
            List of dicts with: title, url, duration, channel
        """
        if not _ytdlp_available:
            logger.warning("yt-dlp not available")
            return []

        try:
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "default_search": "ytsearch5",
                "skip_download": True,
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"ytsearch5:{query}", download=False)

            if not info or "entries" not in info:
                return []

            songs = []
            for entry in info["entries"]:
                if entry:
                    songs.append({
                        "title": entry.get("title", "Unknown"),
                        "url": f"https://www.youtube.com/watch?v={entry.get('id', '')}",
                        "duration": entry.get("duration_string", "Unknown"),
                        "channel": entry.get("channel", entry.get("uploader", "Unknown")),
                        "thumbnail": entry.get("thumbnail", ""),
                    })

            logger.info(f"Found {len(songs)} YouTube results for: {query}")
            return songs

        except Exception as e:
            logger.error(f"YouTube search error: {e}")
            return []

    # ─── Core Playback ───────────────────────────────────────

    def play_song(self, query: str, auto_queue: bool = True):
        """
        Search for a song on YouTube and start playing it.
        If auto_queue is True, also add next results to the queue.
        
        Args:
            query: Song name or search query
            auto_queue: Whether to queue up additional results
        """
        if not _ytdlp_available:
            self._set_status("error")
            return

        # Stop current playback
        self.stop()

        # Search
        results = self.search_youtube(query)
        if not results:
            self._set_status("error")
            return

        # Set up queue
        self._queue = results
        self._queue_index = 0

        # Start playing first song
        self._play_current_song()

    def _play_current_song(self):
        """Play the song at the current queue index."""
        if not self._queue or self._queue_index >= len(self._queue):
            self._set_state("stopped")
            return

        song = self._queue[self._queue_index]
        self._current_song = song

        # Update metadata for UI
        if self._metadata_callback:
            try:
                self._metadata_callback({
                    "title": song.get("title", "Unknown"),
                    "artist": song.get("channel", "Unknown"),
                    "duration": song.get("duration", ""),
                    "state": "playing",
                })
            except Exception:
                pass

        # Start streaming in a thread
        self._stop_event.clear()
        self._play_thread = threading.Thread(
            target=self._stream_and_play,
            args=(song,),
            daemon=True,
            name="MusicPlayer-Stream"
        )
        self._play_thread.start()

    def _stream_and_play(self, song: dict):
        """
        Get stream URL from yt-dlp and play it.
        If the stream fails, tries the next result.
        """
        url = song.get("url", "")
        if not url:
            self._on_stream_failed()
            return

        try:
            # Get stream URL using yt-dlp
            ydl_opts = {
                "format": "bestaudio/best",
                "quiet": True,
                "no_warnings": True,
                "extract_flat": False,
                "socket_timeout": 10,
                "retries": 3,
                "fragment_retries": 3,
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            stream_url = info.get("url") or info.get("formats", [{}])[-1].get("url")
            if not stream_url:
                logger.error("No stream URL found")
                self._on_stream_failed()
                return

            logger.info(f"Streaming: {song.get('title', 'Unknown')}")

            # Load and play the stream
            if not self._pygame_initialized:
                self._init_pygame()

            # yt-dlp gives us a direct URL — pygame can play it
            sound = pygame.mixer.Sound(stream_url)
            sound.set_volume(self._volume)

            channel = self._get_music_channel()
            if channel:
                channel.play(sound)
                self._original_volume = self._volume
                self._set_state("playing")

            # Wait for playback to finish or stop
            while (pygame.mixer.get_busy() or (channel and channel.get_busy())) and not self._stop_event.is_set():
                pygame.time.Clock().tick(10)

                # Update waveform data for equalizer
                if self._waveform_callback:
                    try:
                        # Simulate waveform from volume level
                        import random
                        wave = [self._volume * random.uniform(0.3, 1.0) for _ in range(32)]
                        self._waveform_callback(wave)
                    except Exception:
                        pass

            sound.stop()
            del sound

            # Check if we should continue to next song
            if not self._stop_event.is_set():
                self._on_song_finished()

        except Exception as e:
            logger.error(f"Stream error for '{song.get('title')}': {e}")
            self._on_stream_failed()

    def _on_song_finished(self):
        """Called when the current song finishes playing."""
        with self._lock:
            if self._repeat:
                # Replay current song
                self._play_current_song()
            elif self._queue_index < len(self._queue) - 1:
                # Play next song
                self._queue_index += 1
                self._play_current_song()
            else:
                # End of queue
                self._set_state("stopped")
                if self._metadata_callback:
                    try:
                        self._metadata_callback({
                            "title": "",
                            "artist": "",
                            "duration": "",
                            "state": "stopped",
                        })
                    except Exception:
                        pass

    def _on_stream_failed(self):
        """Called when streaming fails — tries next result."""
        logger.warning("Stream failed, trying next result")
        with self._lock:
            if self._queue_index < len(self._queue) - 1:
                self._queue_index += 1
                self._play_current_song()
            else:
                self._set_state("stopped")

    # ─── Controls ────────────────────────────────────────────

    def pause(self):
        """Pause current playback."""
        channel = self._get_music_channel()
        if channel and channel.get_busy():
            channel.pause()
            self._set_state("paused")
            if self._metadata_callback:
                try:
                    meta = {
                        "title": self._current_song.get("title", ""),
                        "artist": self._current_song.get("channel", ""),
                        "duration": self._current_song.get("duration", ""),
                        "state": "paused",
                    }
                    self._metadata_callback(meta)
                except Exception:
                    pass
            logger.info("Music paused")

    def resume_play(self):
        """Resume paused playback."""
        if self._state == "paused":
            channel = self._get_music_channel()
            if channel:
                channel.unpause()
                self._set_state("playing")
                if self._metadata_callback:
                    try:
                        meta = {
                            "title": self._current_song.get("title", ""),
                            "artist": self._current_song.get("channel", ""),
                            "duration": self._current_song.get("duration", ""),
                            "state": "playing",
                        }
                        self._metadata_callback(meta)
                    except Exception:
                        pass
                logger.info("Music resumed")

    def stop(self):
        """Stop all playback."""
        self._stop_event.set()
        self._set_state("stopped")

        channel = self._get_music_channel()
        if channel:
            try:
                channel.stop()
            except Exception:
                pass

        if self._play_thread and self._play_thread.is_alive():
            self._play_thread.join(timeout=2)

        if self._metadata_callback:
            try:
                self._metadata_callback({
                    "title": "",
                    "artist": "",
                    "duration": "",
                    "state": "stopped",
                })
            except Exception:
                pass

        logger.info("Music stopped")

    def next_song(self):
        """Skip to the next song in queue."""
        with self._lock:
            if self._queue_index < len(self._queue) - 1:
                self._stop_event.set()
                if self._play_thread and self._play_thread.is_alive():
                    self._play_thread.join(timeout=2)
                self._queue_index += 1
                self._play_current_song()
                return True
            return False

    def previous_song(self):
        """Go back to the previous song."""
        with self._lock:
            if self._queue_index > 0:
                self._stop_event.set()
                if self._play_thread and self._play_thread.is_alive():
                    self._play_thread.join(timeout=2)
                self._queue_index -= 1
                self._play_current_song()
                return True
            return False

    def set_volume(self, volume: float):
        """
        Set music volume (0.0 to 1.0).
        """
        self._volume = max(0.0, min(1.0, volume))
        channel = self._get_music_channel()
        if channel:
            channel.set_volume(self._volume)
        self._original_volume = self._volume
        logger.debug(f"Music volume set to {self._volume:.0%}")

    def volume_up(self):
        """Increase volume by 10%."""
        self.set_volume(self._volume + 0.1)

    def volume_down(self):
        """Decrease volume by 10%."""
        self.set_volume(self._volume - 0.1)

    def toggle_repeat(self):
        """Toggle repeat mode."""
        self._repeat = not self._repeat
        logger.info(f"Repeat: {'ON' if self._repeat else 'OFF'}")
        return self._repeat

    def toggle_shuffle(self):
        """Toggle shuffle mode — shuffles remaining queue."""
        self._shuffle = not self._shuffle
        if self._shuffle and len(self._queue) > 1:
            # Shuffle remaining songs (keep current)
            remaining = self._queue[self._queue_index + 1:]
            import random
            random.shuffle(remaining)
            self._queue = self._queue[:self._queue_index + 1] + remaining
        logger.info(f"Shuffle: {'ON' if self._shuffle else 'OFF'}")
        return self._shuffle

    # ─── State ───────────────────────────────────────────────

    def _set_state(self, state: str):
        """Set internal state and notify callback."""
        self._state = state
        self._set_status(state)

    def _set_status(self, status: str):
        """Notify status callback."""
        if self._status_callback:
            try:
                self._status_callback(status)
            except Exception:
                pass

    def get_state(self) -> str:
        """Get current playback state."""
        return self._state

    def get_current_song(self) -> dict:
        """Get current song metadata."""
        return dict(self._current_song)

    def get_queue(self) -> List[dict]:
        """Get the current queue."""
        return list(self._queue)

    def get_queue_position(self) -> int:
        """Get current position in queue (0-indexed)."""
        return self._queue_index

    # ─── Music Ducking ───────────────────────────────────────

    def duck_for_speech(self, speaking: bool):
        """
        Duck music volume when SAGE speaks, restore when done.
        
        Args:
            speaking: True when SAGE starts speaking, False when done
        """
        channel = self._get_music_channel()
        if not channel:
            return

        try:
            if speaking:
                # Duck to 20% of current volume
                current = channel.get_volume()
                self._pre_speech_volume = current
                channel.set_volume(current * 0.2)
                logger.debug("Music ducked for speech")
            else:
                # Restore volume
                if hasattr(self, '_pre_speech_volume'):
                    channel.set_volume(self._pre_speech_volume)
                    logger.debug("Music volume restored after speech")
        except Exception as e:
            logger.error(f"Music ducking error: {e}")

    # ─── Callbacks ───────────────────────────────────────────

    def set_status_callback(self, callback: Callable[[str], None]):
        """Set callback for state changes: playing, paused, stopped, error."""
        self._status_callback = callback

    def set_metadata_callback(self, callback: Callable[[dict], None]):
        """Set callback for song metadata updates."""
        self._metadata_callback = callback

    def set_waveform_callback(self, callback):
        """Set callback for equalizer animation."""
        self._waveform_callback = callback

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Stop playback and clean up resources."""
        self.stop()
        if pygame.mixer.get_init():
            try:
                pygame.mixer.stop()
            except Exception:
                pass
        logger.info("MusicPlayer cleanup complete")

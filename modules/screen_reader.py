"""
SAGE 2.0 — Screen Reader Module
=================================
Takes screenshots and sends them to Claude Vision API for analysis.

Features:
  - Screenshot using Pillow (fast, no dependencies on OS tools)
  - Compresses to JPEG at 1280x720 before sending (saves bandwidth)
  - Keeps in memory only — never saves to disk
  - Commands: "what's on my screen", "read my screen", "summarize this page",
    "help me with this", "what should I do here", "translate this"
  - Futuristic overlay window during capture
  - Auto-resizes to optimal size for Claude Vision API
"""

import base64
import io
import logging
import time
from typing import Optional

from PIL import Image

try:
    import pyautogui
    _pyautogui_available = True
except ImportError:
    _pyautogui_available = False

try:
    import cv2
    import numpy as np
    _opencv_available = True
except ImportError:
    _opencv_available = False

logger = logging.getLogger("sage.screen_reader")

# ─── Constants ───────────────────────────────────────────────
TARGET_WIDTH = 1280
TARGET_HEIGHT = 720
JPEG_QUALITY = 80  # Lower = smaller file, less bandwidth
CYAN = (0, 255, 255)


class ScreenReader:
    """
    Screen reading — takes screenshots for Claude Vision analysis.
    
    Usage:
        sr = ScreenReader()
        
        # Capture screen and get base64 for Claude
        base64_data = sr.capture_screen()
        if base64_data:
            response = brain.ask_with_image(
                "What is on this screen?",
                base64_data
            )
        
        sr.cleanup()
    """

    def __init__(self):
        """Initialize screen reader."""
        self._available = _pyautogui_available
        self._last_capture = None
        self._last_capture_base64 = None

        logger.info(f"ScreenReader initialized — available: {self._available}")

    def is_available(self) -> bool:
        """Check if screen reading is available."""
        return self._available

    # ─── Screen Capture ──────────────────────────────────────

    def capture_screen(self) -> Optional[str]:
        """
        Take a screenshot and return as base64-encoded JPEG.
        Resizes to 1280x720 for optimal bandwidth usage.
        
        Returns:
            Base64-encoded JPEG string, or None on failure
        """
        if not self._available:
            logger.warning("Screen reading not available (pyautogui not installed)")
            return None

        print("  [SAGE] Scanning your screen...")

        try:
            # Take screenshot using pyautogui (uses Pillow internally)
            screenshot = pyautogui.screenshot()

            # Convert PIL Image to the right format
            screenshot = screenshot.convert("RGB")

            # Resize if too large (maintain aspect ratio)
            w, h = screenshot.size
            if w > TARGET_WIDTH or h > TARGET_HEIGHT:
                scale = min(TARGET_WIDTH / w, TARGET_HEIGHT / h)
                new_w = int(w * scale)
                new_h = int(h * scale)
                screenshot = screenshot.resize((new_w, new_h), Image.LANCZOS)

            # Compress to JPEG in memory
            buffer = io.BytesIO()
            screenshot.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            buffer.seek(0)

            # Encode to base64
            self._last_capture_base64 = base64.b64encode(buffer.read()).decode("utf-8")

            # Also keep the PIL Image for potential overlay display
            self._last_capture = screenshot

            file_size = len(self._last_capture_base64)
            logger.info(f"Screen captured — {w}x{h} -> {screenshot.size[0]}x{screenshot.size[1]}, "
                       f"size: {file_size} bytes")

            # Show brief capture flash
            self._show_capture_flash(screenshot)

            return self._last_capture_base64

        except Exception as e:
            logger.error(f"Screen capture error: {e}")
            return None

    def _show_capture_flash(self, image):
        """Show a brief flash/preview of the captured screen."""
        try:
            if not _opencv_available:
                return

            # Convert PIL to OpenCV format
            pil_img = image.copy()
            frame = np.array(pil_img)
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

            # Draw overlay
            self._draw_screen_overlay(frame)

            # Show for 1 second
            cv2.namedWindow("SAGE — Screen Scan", cv2.WINDOW_NORMAL)
            cv2.setWindowProperty("SAGE — Screen Scan", cv2.WND_PROP_TOPMOST, 1)
            cv2.imshow("SAGE — Screen Scan", frame)

            start = time.time()
            while time.time() - start < 1.0:
                if cv2.waitKey(1) & 0xFF == 27:
                    break

            cv2.destroyAllWindows()
        except Exception as e:
            logger.warning(f"Screen preview error (non-critical): {e}")
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass

    def _draw_screen_overlay(self, frame):
        """Draw futuristic overlay on the screen capture preview."""
        h, w = frame.shape[:2]

        # Darken the image slightly for HUD effect
        overlay = frame.copy()
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

        # Corner brackets
        bracket_len = 30
        thickness = 2

        cv2.line(frame, (0, 0), (bracket_len, 0), CYAN, thickness)
        cv2.line(frame, (0, 0), (0, bracket_len), CYAN, thickness)
        cv2.line(frame, (w - 1, 0), (w - bracket_len - 1, 0), CYAN, thickness)
        cv2.line(frame, (w - 1, 0), (w - 1, bracket_len), CYAN, thickness)
        cv2.line(frame, (0, h - 1), (bracket_len, h - 1), CYAN, thickness)
        cv2.line(frame, (0, h - 1), (0, h - bracket_len - 1), CYAN, thickness)
        cv2.line(frame, (w - 1, h - 1), (w - bracket_len - 1, h - 1), CYAN, thickness)
        cv2.line(frame, (w - 1, h - 1), (w - 1, h - bracket_len - 1), CYAN, thickness)

        # Scanning line
        for i in range(0, h, 3):
            cv2.line(frame, (0, i), (w, i), CYAN, 1)

        # HUD text
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, f"SCREEN SCAN — {timestamp}",
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, CYAN, 2)
        cv2.putText(frame, f"SIZE: {w}x{h}",
                    (10, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, CYAN, 1)
        cv2.putText(frame, "SAGE SCREEN ANALYSIS",
                    (w // 2 - 90, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, CYAN, 1)

    # ─── Screen Analysis Prompts ─────────────────────────────

    def get_screen_prompt(self, user_command: str) -> str:
        """
        Build a Claude prompt based on what the user wants to know about the screen.
        
        Args:
            user_command: What the user asked about the screen
            
        Returns:
            Prompt text for Claude Vision API
        """
        cmd = user_command.lower().strip()

        if "read" in cmd and "screen" in cmd:
            return "Read all the text on this screen. List the important content in order from top to bottom."

        elif "summarize" in cmd:
            return "Summarize what is on this screen. What is the user looking at? What are the key elements?"

        elif "translate" in cmd:
            return "Identify all text on this screen and translate it to English. Show both original and translation."

        elif "help" in cmd or "what should" in cmd:
            return "Look at this screen carefully. What is the user working on? What would be helpful to tell them? Point out any errors, important buttons, or next steps."

        elif "what" in cmd and "screen" in cmd:
            return "Describe everything on this screen. What applications are open? What content is visible? What is the user doing?"

        elif "error" in cmd or "problem" in cmd or "issue" in cmd:
            return "Look at this screen for any errors, warnings, or problems. What is wrong? What should the user do to fix it?"

        else:
            return f"Analyze this screenshot. The user is asking: {user_command}. Describe what you see and answer their question."

    def get_last_capture(self):
        """
        Get the last captured screen (PIL Image).
        Useful for debugging or additional processing.
        """
        return self._last_capture

    def get_last_capture_base64(self) -> Optional[str]:
        """Get the last captured screen as base64."""
        return self._last_capture_base64

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Release resources and clear cached captures."""
        self._last_capture = None
        self._last_capture_base64 = None
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        logger.info("ScreenReader cleanup complete")

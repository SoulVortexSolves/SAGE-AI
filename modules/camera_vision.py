"""
SAGE 2.0 — Camera Vision Module
=================================
Captures webcam frames and sends them to Claude for visual analysis.

Features:
  - Single frame capture — opens camera, takes 1 photo, closes immediately (saves RAM)
  - Resizes to 1280x720 before encoding (saves bandwidth)
  - Base64 encodes for Claude Vision API
  - Futuristic camera UI window with cyan overlay and corner brackets
  - Supports commands: "what do you see", "who is this", "read this",
    "analyze this object", "how many people", "what is my expression"
"""

import os
import cv2
import base64
import logging
import time
from typing import Optional

logger = logging.getLogger("sage.camera_vision")

# ─── Constants ───────────────────────────────────────────────
CAPTURE_WIDTH = 1280
CAPTURE_HEIGHT = 720
JPEG_QUALITY = 85  # Balance between quality and file size
CYAN = (0, 255, 255)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


class CameraVision:
    """
    Webcam vision — captures frames for Claude Vision API.
    
    Usage:
        vision = CameraVision()
        
        # Capture a frame and get base64 for Claude
        base64_data = vision.capture_frame()
        if base64_data:
            # Send to Claude Vision API
            response = brain.ask_with_image(
                "What do you see in this image?",
                base64_data
            )
        
        vision.cleanup()
    """

    def __init__(self):
        """Initialize camera vision."""
        self._camera_available = self._check_camera()
        self._last_frame = None
        self._last_frame_base64 = None

        logger.info(f"CameraVision initialized — available: {self._camera_available}")

    def _check_camera(self) -> bool:
        """Check if a webcam is available."""
        try:
            cap = cv2.VideoCapture(0)
            if cap.isOpened():
                ret, _ = cap.read()
                cap.release()
                return ret
            return False
        except Exception:
            return False

    def is_available(self) -> bool:
        """Check if camera is available."""
        return self._camera_available

    # ─── Frame Capture ───────────────────────────────────────

    def capture_frame(self) -> Optional[str]:
        """
        Capture a single frame from the webcam.
        Opens camera, takes 1 photo, closes immediately.
        
        Returns:
            Base64-encoded JPEG string, or None on failure
        """
        if not self._camera_available:
            logger.warning("Camera not available")
            return None

        print("  [SAGE] Activating visual sensors...")

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            logger.error("Could not open camera")
            return None

        # Set resolution
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAPTURE_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAPTURE_HEIGHT)

        try:
            # Warm-up: skip first few frames (auto-exposure adjustment)
            for _ in range(5):
                cap.read()

            # Capture the actual frame
            ret, frame = cap.read()
            if not ret:
                logger.error("Failed to capture frame")
                return None

            self._last_frame = frame

            # Resize to target size if needed
            h, w = frame.shape[:2]
            if w > CAPTURE_WIDTH or h > CAPTURE_HEIGHT:
                # Maintain aspect ratio
                scale = min(CAPTURE_WIDTH / w, CAPTURE_HEIGHT / h)
                new_w = int(w * scale)
                new_h = int(h * scale)
                frame = cv2.resize(frame, (new_w, new_h))

            # Encode to JPEG
            _, buffer = cv2.imencode(".jpg", frame, [
                cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY
            ])

            # Convert to base64
            self._last_frame_base64 = base64.b64encode(buffer).decode("utf-8")

            # Show capture preview briefly
            self._show_capture_preview(frame)

            logger.info(f"Frame captured — size: {len(self._last_frame_base64)} bytes")
            return self._last_frame_base64

        finally:
            cap.release()
            logger.debug("Camera released after capture")

    def _show_capture_preview(self, frame):
        """Show a brief futuristic preview of the captured frame."""
        try:
            h, w = frame.shape[:2]

            # Draw overlay
            self._draw_vision_overlay(frame)

            # Show for 1.5 seconds then auto-close
            cv2.namedWindow("SAGE — Visual Sensor Capture", cv2.WINDOW_NORMAL)
            cv2.setWindowProperty("SAGE — Visual Sensor Capture", cv2.WND_PROP_TOPMOST, 1)
            cv2.imshow("SAGE — Visual Sensor Capture", frame)

            start = time.time()
            while time.time() - start < 1.5:
                if cv2.waitKey(1) & 0xFF == 27:  # ESC to close early
                    break

            cv2.destroyAllWindows()
        except Exception as e:
            logger.warning(f"Preview window error (non-critical): {e}")
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass

    def _draw_vision_overlay(self, frame):
        """Draw futuristic overlay on the capture preview."""
        h, w = frame.shape[:2]

        # Corner brackets (targeting reticle style)
        bracket_len = 40
        thickness = 2

        # Top-left
        cv2.line(frame, (0, 0), (bracket_len, 0), CYAN, thickness)
        cv2.line(frame, (0, 0), (0, bracket_len), CYAN, thickness)
        # Top-right
        cv2.line(frame, (w - 1, 0), (w - bracket_len - 1, 0), CYAN, thickness)
        cv2.line(frame, (w - 1, 0), (w - 1, bracket_len), CYAN, thickness)
        # Bottom-left
        cv2.line(frame, (0, h - 1), (bracket_len, h - 1), CYAN, thickness)
        cv2.line(frame, (0, h - 1), (0, h - bracket_len - 1), CYAN, thickness)
        # Bottom-right
        cv2.line(frame, (w - 1, h - 1), (w - bracket_len - 1, h - 1), CYAN, thickness)
        cv2.line(frame, (w - 1, h - 1), (w - 1, h - bracket_len - 1), CYAN, thickness)

        # Center crosshair
        cx, cy = w // 2, h // 2
        cv2.line(frame, (cx - 15, cy), (cx + 15, cy), CYAN, 1)
        cv2.line(frame, (cx, cy - 15), (cx, cy + 15), CYAN, 1)

        # Scanning lines
        for i in range(0, h, 4):
            alpha = 0.03
            cv2.line(frame, (0, i), (w, i), CYAN, 1)

        # HUD text
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(frame, f"CAPTURED — {timestamp}",
                    (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, CYAN, 2)
        cv2.putText(frame, f"RESOLUTION: {w}x{h}",
                    (10, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, CYAN, 1)
        cv2.putText(frame, "SAGE VISION SYSTEM",
                    (w // 2 - 80, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, CYAN, 1)

    # ─── Vision Commands ─────────────────────────────────────

    def get_vision_prompt(self, user_command: str) -> str:
        """
        Build a Claude Vision prompt based on the user's command.
        
        Args:
            user_command: What the user asked about the image
            
        Returns:
            Prompt text to send to Claude along with the image
        """
        cmd = user_command.lower().strip()

        if "who is this" in cmd or "who" in cmd:
            return "Who is in this image? If you can identify the person, tell me. If not, describe them in detail."

        elif "read this" in cmd or "text" in cmd or "write" in cmd:
            return "Read all the text visible in this image. Quote it exactly as it appears."

        elif "how many" in cmd or "count" in cmd or "people" in cmd:
            return "How many people and objects do you see in this image? Count and describe each one."

        elif "expression" in cmd or "emotion" in cmd or "feeling" in cmd:
            return "What is the facial expression and emotional state of the person in this image?"

        elif "what" in cmd or "describe" in cmd or "see" in cmd or "analyze" in cmd or "object" in cmd:
            return "Describe everything you see in this image in detail. Objects, people, text, colors, layout."

        else:
            return f"Analyze this image. The user is asking: {user_command}"

    def get_last_frame(self):
        """
        Get the last captured frame (numpy array).
        Useful for debugging or additional processing.
        """
        return self._last_frame

    def get_last_frame_base64(self) -> Optional[str]:
        """Get the last captured frame as base64."""
        return self._last_frame_base64

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Release resources and clear cached frames."""
        self._last_frame = None
        self._last_frame_base64 = None
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        logger.info("CameraVision cleanup complete")

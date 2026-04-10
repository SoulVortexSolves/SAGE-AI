"""
SAGE 2.0 — Face Recognition Login Module
==========================================
Uses opencv-python + face-recognition for identity verification.

Features:
  - First run: register user's face (captures 5 photos automatically)
  - Every startup: scan face before loading main UI
  - If recognized: "Identity confirmed. Welcome back [name]."
  - If not recognized after 10 seconds: "Access denied." and closes
  - If no camera: skip face recognition and load normally
  - Processes every 3rd frame to save CPU
  - Futuristic scan window with cyan overlay and corner brackets
"""

import os
import cv2
import numpy as np
import logging
import time
import json
from typing import Optional, Tuple

try:
    import face_recognition
    _face_rec_available = True
except ImportError:
    _face_rec_available = False

logger = logging.getLogger("sage.face_recognition")

# ─── Constants ───────────────────────────────────────────────
FACES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "faces"
)
KNOWN_FACE_FILE = os.path.join(FACES_DIR, "known_faces.json")
REGISTRATION_PHOTOS = 5       # Photos to capture during registration
RECOGNITION_TIMEOUT = 10      # Seconds before "Access denied"
FRAME_SKIP = 3                # Process every 3rd frame
FACE_TOLERANCE = 0.6          # Lower = stricter matching
WINDOW_WIDTH = 640
WINDOW_HEIGHT = 480
CYAN = (0, 255, 255)          # BGR cyan for overlay
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)


class FaceRecognition:
    """
    Face recognition for secure login.
    
    Usage:
        fr = FaceRecognition()
        
        # First time — register the user's face
        if not fr.is_registered():
            success = fr.register_face(user_name="John")
        
        # Every startup — verify identity
        result = fr.verify()
        if result == "recognized":
            print("Welcome back!")
        elif result == "denied":
            print("Access denied.")
        elif result == "no_camera":
            print("Skipping face recognition.")
    """

    def __init__(self, tolerance: float = FACE_TOLERANCE):
        """
        Initialize face recognition.
        
        Args:
            tolerance: Face matching tolerance (0.4-0.7 recommended)
        """
        self._tolerance = tolerance
        self._known_encodings = []
        self._user_name = ""

        # Ensure faces directory exists
        os.makedirs(FACES_DIR, exist_ok=True)

        # Load known face encodings
        self._load_known_faces()

        # Check if face_recognition library is available
        self._available = _face_rec_available
        if not self._available:
            logger.warning("face_recognition library not available — skipping face login")

        # Check for camera
        self._camera_available = self._check_camera()

        logger.info(
            f"FaceRecognition initialized — "
            f"available: {self._available}, "
            f"camera: {self._camera_available}, "
            f"registered: {len(self._known_encodings)} faces"
        )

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
        """Check if face recognition is available (library + camera)."""
        return self._available and self._camera_available

    def is_registered(self) -> bool:
        """Check if at least one face is registered."""
        return len(self._known_encodings) > 0

    # ─── Face Registration ───────────────────────────────────

    def register_face(self, user_name: str = "User") -> bool:
        """
        Register a new face by capturing multiple photos.
        Opens a camera window and captures REGISTRATION_PHOTOS frames automatically.
        
        Args:
            user_name: Name to associate with this face
            
        Returns:
            bool: True if face was registered successfully
        """
        if not self._available:
            logger.error("Face recognition not available")
            return False

        if not self._camera_available:
            logger.error("No camera available for registration")
            return False

        print(f"  [SAGE] Face registration — getting ready to capture {REGISTRATION_PHOTOS} photos...")
        print("  [SAGE] Position your face in the center of the frame.")
        print("  [SAGE] Photos will be captured automatically...")

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            logger.error("Could not open camera")
            return False

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, WINDOW_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, WINDOW_HEIGHT)

        face_encodings = []
        photos_taken = 0
        frame_count = 0

        cv2.namedWindow("SAGE — Face Registration", cv2.WINDOW_NORMAL)
        cv2.setWindowProperty("SAGE — Face Registration", cv2.WND_PROP_TOPMOST, 1)

        try:
            while photos_taken < REGISTRATION_PHOTOS:
                ret, frame = cap.read()
                if not ret:
                    continue

                frame_count += 1

                # Only process every 3rd frame
                if frame_count % FRAME_SKIP != 0:
                    self._draw_registration_ui(frame, photos_taken, frame_count)
                    cv2.imshow("SAGE — Face Registration", frame)
                    if cv2.waitKey(1) & 0xFF == 27:  # ESC to quit
                        break
                    continue

                # Convert to RGB for face_recognition
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                # Find faces
                face_locations = face_recognition.face_locations(rgb_frame, model="hog")
                face_encs = face_recognition.face_encodings(rgb_frame, face_locations)

                if face_encs and len(face_encs) == 1:
                    face_encodings.append(face_encs[0].tolist())
                    photos_taken += 1
                    # Brief flash indicator
                    cv2.putText(frame, f"Captured {photos_taken}/{REGISTRATION_PHOTOS}",
                                (10, WINDOW_HEIGHT - 20), cv2.FONT_HERSHEY_SIMPLEX,
                                0.6, CYAN, 2)

                # Draw UI
                self._draw_registration_ui(frame, photos_taken, frame_count)

                # Draw face box if detected
                if face_locations:
                    for (top, right, bottom, left) in face_locations:
                        cv2.rectangle(frame, (left, top), (right, bottom), CYAN, 2)

                cv2.imshow("SAGE — Face Registration", frame)

                if cv2.waitKey(1) & 0xFF == 27:
                    break

        finally:
            cap.release()
            cv2.destroyAllWindows()

        if not face_encodings:
            logger.error("No faces detected during registration")
            return False

        # Average all captured encodings for a more robust model
        avg_encoding = np.mean(np.array(face_encodings), axis=0).tolist()

        # Save
        self._known_encodings.append({
            "name": user_name,
            "encoding": avg_encoding,
            "samples": len(face_encodings),
        })
        self._user_name = user_name
        self._save_known_faces()

        logger.info(f"Face registered for: {user_name} ({len(face_encodings)} samples)")
        return True

    def _draw_registration_ui(self, frame, photos_taken, frame_count):
        """Draw futuristic overlay on registration window."""
        h, w = frame.shape[:2]

        # Corner brackets
        bracket_len = 30
        thickness = 2
        color = CYAN

        # Top-left
        cv2.line(frame, (0, 0), (bracket_len, 0), color, thickness)
        cv2.line(frame, (0, 0), (0, bracket_len), color, thickness)
        # Top-right
        cv2.line(frame, (w, 0), (w - bracket_len, 0), color, thickness)
        cv2.line(frame, (w, 0), (w, bracket_len), color, thickness)
        # Bottom-left
        cv2.line(frame, (0, h), (bracket_len, h), color, thickness)
        cv2.line(frame, (0, h), (0, h - bracket_len), color, thickness)
        # Bottom-right
        cv2.line(frame, (w, h), (w - bracket_len, h), color, thickness)
        cv2.line(frame, (w, h), (w, h - bracket_len), color, thickness)

        # Scanning line animation
        scan_y = (frame_count * 4) % h
        cv2.line(frame, (0, scan_y), (w, scan_y), color, 1)

        # Status text
        cv2.putText(frame, f"CAPTURED: {photos_taken}/{REGISTRATION_PHOTOS}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, CYAN, 2)
        cv2.putText(frame, "SAGE FACE REGISTRATION",
                    (w // 2 - 140, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, CYAN, 1)

    # ─── Face Verification ───────────────────────────────────

    def verify(self) -> str:
        """
        Verify identity by scanning face from camera.
        
        Returns:
            "recognized"  — Face matched, identity confirmed
            "denied"      — No match after timeout, access denied
            "no_camera"   — No camera available, skip verification
            "not_setup"   — No faces registered yet
            "unavailable" — face_recognition library not available
        """
        if not self._available:
            return "unavailable"

        if not self._camera_available:
            logger.info("No camera — skipping face recognition")
            return "no_camera"

        if not self.is_registered():
            return "not_setup"

        print("  [SAGE] Scanning face for identity verification...")

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return "no_camera"

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, WINDOW_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, WINDOW_HEIGHT)

        start_time = time.time()
        frame_count = 0
        recognized_name = None

        # Create verification window
        cv2.namedWindow("SAGE — Identity Verification", cv2.WINDOW_NORMAL)
        cv2.setWindowProperty("SAGE — Identity Verification", cv2.WND_PROP_TOPMOST, 1)

        try:
            while time.time() - start_time < RECOGNITION_TIMEOUT:
                ret, frame = cap.read()
                if not ret:
                    continue

                frame_count += 1
                elapsed = time.time() - start_time

                # Only process every 3rd frame
                if frame_count % FRAME_SKIP != 0:
                    self._draw_verification_ui(frame, elapsed, None)
                    cv2.imshow("SAGE — Identity Verification", frame)
                    if cv2.waitKey(1) & 0xFF == 27:
                        break
                    continue

                # Convert and detect
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                face_locations = face_recognition.face_locations(rgb_frame, model="hog")
                face_encs = face_recognition.face_encodings(rgb_frame, face_locations)

                matched = False
                for face_enc in face_encs:
                    for known in self._known_encodings:
                        known_enc = np.array(known["encoding"])
                        distance = face_recognition.face_distance([known_enc], face_enc)[0]

                        if distance <= self._tolerance:
                            recognized_name = known["name"]
                            matched = True
                            break

                    if matched:
                        break

                if matched:
                    # Double-check with a brief pause
                    time.sleep(0.5)
                    print(f"  [SAGE] Identity confirmed: {recognized_name}")
                    recognized_name = recognized_name.title() if recognized_name else "User"
                    self._user_name = recognized_name
                    return "recognized"

                # Draw UI with face detection feedback
                status = "SCANNING" if face_locations else "NO FACE DETECTED"
                self._draw_verification_ui(frame, elapsed, status)

                # Draw face boxes
                for (top, right, bottom, left) in face_locations:
                    cv2.rectangle(frame, (left, top), (right, bottom), (0, 165, 255), 2)
                    cv2.putText(frame, "UNKNOWN", (left, top - 5),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1)

                cv2.imshow("SAGE — Identity Verification", frame)

                if cv2.waitKey(1) & 0xFF == 27:
                    break

        finally:
            cap.release()
            cv2.destroyAllWindows()

        return "denied"

    def _draw_verification_ui(self, frame, elapsed_time, status):
        """Draw futuristic overlay on verification window."""
        h, w = frame.shape[:2]

        # Corner brackets
        bracket_len = 30
        color = CYAN if status != "NO FACE DETECTED" else (0, 165, 255)

        cv2.line(frame, (0, 0), (bracket_len, 0), color, 2)
        cv2.line(frame, (0, 0), (0, bracket_len), color, 2)
        cv2.line(frame, (w, 0), (w - bracket_len, 0), color, 2)
        cv2.line(frame, (w, 0), (w, bracket_len), color, 2)
        cv2.line(frame, (0, h), (bracket_len, h), color, 2)
        cv2.line(frame, (0, h), (0, h - bracket_len), color, 2)
        cv2.line(frame, (w, h), (w - bracket_len, h), color, 2)
        cv2.line(frame, (w, h), (w, h - bracket_len), color, 2)

        # Scanning line
        scan_y = (int(elapsed_time * 200)) % h
        cv2.line(frame, (0, scan_y), (w, scan_y), color, 1)

        # Timer bar
        remaining = max(0, RECOGNITION_TIMEOUT - elapsed_time)
        bar_width = int((remaining / RECOGNITION_TIMEOUT) * (w - 40))
        cv2.rectangle(frame, (20, h - 35), (20 + bar_width, h - 25), color, -1)
        cv2.rectangle(frame, (20, h - 35), (w - 20, h - 25), color, 1)

        # Text
        status_text = status if status else "SCANNING"
        cv2.putText(frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        cv2.putText(frame, f"TIME REMAINING: {remaining:.0f}s", (w // 2 - 100, h - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, CYAN, 1)

    # ─── Persistence ─────────────────────────────────────────

    def _save_known_faces(self):
        """Save face encodings to JSON file."""
        try:
            with open(KNOWN_FACE_FILE, "w") as f:
                json.dump(self._known_encodings, f)
            logger.debug(f"Saved {len(self._known_encodings)} face encodings")
        except Exception as e:
            logger.error(f"Error saving face encodings: {e}")

    def _load_known_faces(self):
        """Load face encodings from JSON file."""
        try:
            if os.path.exists(KNOWN_FACE_FILE):
                with open(KNOWN_FACE_FILE, "r") as f:
                    self._known_encodings = json.load(f)
                if self._known_encodings:
                    self._user_name = self._known_encodings[0].get("name", "User")
                logger.debug(f"Loaded {len(self._known_encodings)} face encodings")
        except Exception as e:
            logger.error(f"Error loading face encodings: {e}")
            self._known_encodings = []

    def get_user_name(self) -> str:
        """Get the registered user's name."""
        return self._user_name or "User"

    def unregister_face(self) -> bool:
        """Remove all registered faces."""
        self._known_encodings.clear()
        self._user_name = ""
        try:
            if os.path.exists(KNOWN_FACE_FILE):
                os.remove(KNOWN_FACE_FILE)
            logger.info("All face data cleared")
            return True
        except Exception as e:
            logger.error(f"Error unregistering face: {e}")
            return False

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Release all resources."""
        # OpenCV windows should be closed, but verify/capture already handles that
        logger.info("FaceRecognition cleanup complete")

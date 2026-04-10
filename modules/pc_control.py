"""
SAGE 2.0 — PC Control Module
==============================
Controls the user's Windows PC — apps, system functions, files, browser, windows.

Features:
  - App open/close (Chrome, Notepad, Spotify, etc.)
  - System controls (volume, screenshot, shutdown, lock, etc.)
  - File operations (open folders, create notes)
  - Browser control (search Google, open sites)
  - Window control (minimize, maximize, close)
  - Command detection — recognizes PC control intent before sending to Claude
  - Safety confirmations for destructive actions
"""

import os
import sys
import subprocess
import logging
import threading
import re
from typing import Optional, Tuple, List
from datetime import datetime

try:
    import psutil
except ImportError:
    psutil = None

try:
    import pyautogui
    pyautogui.FAILSAFE = False  # Disable fail-safe for programmatic use
except ImportError:
    pyautogui = None

try:
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from comtypes import CLSCTX_ALL
    from ctypes import cast, POINTER
    _pycaw_available = True
except ImportError:
    _pycaw_available = False

logger = logging.getLogger("sage.pc_control")

# ─── Constants ───────────────────────────────────────────────
DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")
DOCUMENTS = os.path.join(os.path.expanduser("~"), "Documents")
PICTURES = os.path.join(os.path.expanduser("~"), "Pictures")
VIDEOS = os.path.join(os.path.expanduser("~"), "Videos")

# App paths on Windows
APP_PATHS = {
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "google chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "notepad": "notepad.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "spotify": "spotify",  # Will search in PATH
    "whatsapp": "whatsapp",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "task manager": "taskmgr.exe",
    "control panel": "control.exe",
    "settings": "ms-settings:",
    "terminal": "wt.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "photos": "ms-photos:",
    "camera": "microsoft.windows.camera:",
    "store": "ms-windows-store:",
    "discord": "discord",
    "zoom": "zoom",
    "teams": "ms-teams:",
    "slack": "slack",
    "vscode": "code",
    "visual studio code": "code",
}

# Website URLs for browser control
WEBSITE_URLS = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "github": "https://www.github.com",
    "netflix": "https://www.netflix.com",
    "whatsapp web": "https://web.whatsapp.com",
    "whatsapp": "https://web.whatsapp.com",
    "twitter": "https://www.x.com",
    "x": "https://www.x.com",
    "reddit": "https://www.reddit.com",
    "google": "https://www.google.com",
    "amazon": "https://www.amazon.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "linkedin": "https://www.linkedin.com",
    "tiktok": "https://www.tiktok.com",
}


class PCControl:
    """
    PC Control system — manages apps, system, files, browser, and windows.
    
    Usage:
        pc = PCControl()
        result = pc.execute_command("open chrome")
        result = pc.execute_command("screenshot")
        result = pc.execute_command("volume up")
    """

    def __init__(self):
        """Initialize PC control."""
        self._volume_api = None
        if _pycaw_available:
            self._init_volume_api()

        logger.info("PCControl initialized")

    def _init_volume_api(self):
        """Initialize Windows volume control via pycaw."""
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            self._volume_api = cast(interface, POINTER(IAudioEndpointVolume))
            logger.info("Volume API initialized")
        except Exception as e:
            logger.warning(f"Volume API not available: {e}")
            self._volume_api = None

    # ─── Command Detection ───────────────────────────────────

    def detect_pc_command(self, text: str) -> Optional[dict]:
        """
        Detect if text contains a PC control command.
        Called BEFORE sending to Claude — handles commands instantly.

        Args:
            text: User's input text

        Returns:
            dict with keys: action, target, description
            None if no PC command detected
        """
        text_lower = text.lower().strip()

        # ── Check for compound commands (multiple actions joined by "and") ──
        commands = self._parse_compound_command(text_lower)
        if len(commands) > 1:
            # Return the first command, but store all in a special field
            return {
                "action": commands[0]["action"],
                "target": commands[0]["target"],
                "description": commands[0]["description"],
                "compound_commands": commands,  # All detected commands
            }

        # ── App control ──
        # "open chrome", "close notepad", "launch spotify"
        open_match = re.search(
            r'(?:open|launch|start|run)\s+(.+?)(?:\.|\s+please|\s+now)?$',
            text_lower
        )
        if open_match:
            app_name = open_match.group(1).strip()
            # Clean up common words
            app_name = app_name.replace("please", "").replace("now", "").strip()
            app_name = self._resolve_app_name(app_name)
            if app_name:
                return {
                    "action": "open_app",
                    "target": app_name,
                    "description": f"Opening {app_name}",
                }

        close_match = re.search(
            r'(?:close|quit|kill|exit|stop)\s+(.+?)(?:\.|\s+please|\s+now)?$',
            text_lower
        )
        if close_match:
            app_name = close_match.group(1).strip()
            app_name = self._resolve_app_name(app_name)
            if app_name:
                return {
                    "action": "close_app",
                    "target": app_name,
                    "description": f"Closing {app_name}",
                }

        # ── System control ──
        system_commands = {
            "screenshot": self._cmd_screenshot,
            "take a screenshot": self._cmd_screenshot,
            "capture screen": self._cmd_screenshot,
            "what time is it": self._cmd_time,
            "what's the time": self._cmd_time,
            "current time": self._cmd_time,
            "what day is it": self._cmd_date,
            "what's today": self._cmd_date,
            "today's date": self._cmd_date,
            "what's the date": self._cmd_date,
            "check battery": self._cmd_battery,
            "battery status": self._cmd_battery,
            "battery level": self._cmd_battery,
            "volume up": self._cmd_volume_up,
            "volume down": self._cmd_volume_down,
            "mute": self._cmd_mute,
            "unmute": self._cmd_unmute,
            "volume mute": self._cmd_mute,
            "volume unmute": self._cmd_unmute,
            "lock computer": self._cmd_lock,
            "lock pc": self._cmd_lock,
            "lock my computer": self._cmd_lock,
            "shutdown": self._cmd_shutdown,
            "shut down": self._cmd_shutdown,
            "restart": self._cmd_restart,
            "reboot": self._cmd_restart,
            "sleep": self._cmd_sleep,
            "go to sleep": self._cmd_sleep,
            "empty recycle bin": self._cmd_recycle_bin,
            "clear recycle bin": self._cmd_recycle_bin,
        }

        for cmd_text, cmd_func in system_commands.items():
            if cmd_text in text_lower:
                return {
                    "action": "system",
                    "target": cmd_func,
                    "description": cmd_text.title(),
                }

        # ── File control ──
        folder_commands = {
            "open downloads": lambda: self._open_folder(DOWNLOADS, "Downloads"),
            "open downloads folder": lambda: self._open_folder(DOWNLOADS, "Downloads"),
            "open desktop": lambda: self._open_folder(DESKTOP, "Desktop"),
            "open desktop folder": lambda: self._open_folder(DESKTOP, "Desktop"),
            "open documents": lambda: self._open_folder(DOCUMENTS, "Documents"),
            "open documents folder": lambda: self._open_folder(DOCUMENTS, "Documents"),
            "open pictures": lambda: self._open_folder(PICTURES, "Pictures"),
            "open pictures folder": lambda: self._open_folder(PICTURES, "Pictures"),
            "open videos": lambda: self._open_folder(VIDEOS, "Videos"),
            "open videos folder": lambda: self._open_folder(VIDEOS, "Videos"),
            "create note": lambda: self._create_note(),
            "create a note": lambda: self._create_note(),
            "create text note": lambda: self._create_note(),
            "make a note": lambda: self._create_note(),
        }

        for cmd_text, cmd_func in folder_commands.items():
            if cmd_text in text_lower:
                result = cmd_func()
                return {
                    "action": "file",
                    "target": result.get("description", cmd_text),
                    "description": result.get("description", cmd_text),
                    "detail": result,
                }

        # ── Browser control ──
        # "search google for X"
        google_match = re.search(r'(?:search\s+)?google\s+(?:for\s+)?(.+)', text_lower)
        if google_match:
            query = google_match.group(1).strip()
            return {
                "action": "browser",
                "target": f"https://www.google.com/search?q={query.replace(' ', '+')}",
                "description": f"Searching Google for: {query}",
            }

        # "search for X" (standalone)
        search_for = re.search(r'search\s+(?:for\s+)?(.+)', text_lower)
        if search_for:
            query = search_for.group(1).strip()
            # Remove trailing words that aren't part of the search
            query = query.replace("please", "").replace("now", "").strip()
            return {
                "action": "browser",
                "target": f"https://www.google.com/search?q={query.replace(' ', '+')}",
                "description": f"Searching Google for: {query}",
            }

        # "open X and search for Y" - compound browser+search
        browser_search = re.search(r'(?:open|launch)\s+(\w+)\s+and\s+search\s+(?:for\s+)?(.+)', text_lower)
        if browser_search:
            site = browser_search.group(1).strip()
            query = browser_search.group(2).strip()

            # Map site to URL
            url = WEBSITE_URLS.get(site, f"https://www.{site}.com")
            search_url = f"https://www.google.com/search?q={query.replace(' ', '+')}"

            return {
                "action": "browser",
                "target": search_url,
                "description": f"Opening {site.title()} and searching for: {query}",
                "search_query": query,
            }

        # "search for X on Y"
        search_on = re.search(r'search\s+(?:for\s+)?(.+?)\s+(?:on|in)\s+(\w+)', text_lower)
        if search_on:
            query = search_on.group(1).strip()
            site = search_on.group(2).strip()
            url = WEBSITE_URLS.get(site, f"https://www.google.com/search?q={query.replace(' ', '+')}")
            if site == "google":
                url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
            elif site == "youtube":
                url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
            return {
                "action": "browser",
                "target": url,
                "description": f"Searching {site.title()} for: {query}",
            }

        # "open youtube/gmail/etc"
        for site_name, url in WEBSITE_URLS.items():
            if f"open {site_name}" in text_lower or f"go to {site_name}" in text_lower:
                return {
                    "action": "browser",
                    "target": url,
                    "description": f"Opening {site_name.title()}",
                }

        # ── Window control ──
        if any(w in text_lower for w in ["minimize all", "minimize all windows", "minimize everything", "show desktop"]):
            return {
                "action": "window",
                "target": "minimize_all",
                "description": "Minimizing all windows",
            }

        if any(w in text_lower for w in ["maximize window", "maximize this", "full screen"]):
            return {
                "action": "window",
                "target": "maximize",
                "description": "Maximizing current window",
            }

        if any(w in text_lower for w in ["close this window", "close current window", "close window"]):
            return {
                "action": "window",
                "target": "close",
                "description": "Closing current window",
            }

        return None

    def _parse_compound_command(self, text: str) -> list:
        """
        Parse compound commands like 'open chrome and search for dog'.
        Returns a list of individual command dicts.
        """
        commands = []

        # Split on "and", "then", ";", or ","
        parts = re.split(r'\s+(?:and|then)\s+|;\s*|,\s+(?:then\s+)?', text)
        parts = [p.strip() for p in parts if p.strip()]

        if len(parts) <= 1:
            return []

        for part in parts:
            cmd = self.detect_pc_command(part)
            if cmd:
                commands.append(cmd)

        return commands

    def execute_compound_commands(self, commands: list) -> str:
        """
        Execute a list of commands in sequence.
        Returns a combined result message.
        """
        messages = []
        for i, cmd in enumerate(commands):
            result = self.execute_command(cmd)
            msg = result.get("message", "Done")

            # If this is an "open app" followed by a "search for X" type command,
            # we need to handle the search part after the app opens
            if i < len(commands) - 1 and cmd.get("action") == "open_app":
                # Check if next command is a search
                next_cmd = commands[i + 1]
                if next_cmd.get("action") == "browser" or "search" in next_cmd.get("description", "").lower():
                    # Open the app, wait, then search
                    time.sleep(2)  # Wait for app to launch
                    # Use pyautogui to do the search
                    query = next_cmd.get("target", "")
                    if query.startswith("http"):
                        # It's a URL, open it directly
                        self._open_url(query)
                        messages.append(f"Opened app and searching for: {next_cmd.get('description', 'query')}")
                        # Skip next command since we handled it
                        commands[i + 1] = None
                    else:
                        # Try to type in the search bar
                        if pyautogui:
                            pyautogui.hotkey("ctrl", "l")  # Focus address bar
                            time.sleep(0.3)
                            pyautogui.write(query, interval=0.02)
                            time.sleep(0.3)
                            pyautogui.press("enter")
                            messages.append(f"Opened app and searching for: {query}")
                            commands[i + 1] = None
                    continue

            messages.append(msg)

        # Filter out None entries (handled commands)
        messages = [m for m in messages if m]
        return " ".join(messages) if messages else "Done."

    # ─── Command Execution ───────────────────────────────────

    def execute_command(self, command: str) -> dict:
        """
        Execute a PC control command.
        
        Args:
            command: The detected command dict from detect_pc_command()
            
        Returns:
            dict with keys: success (bool), message (str)
        """
        if not command:
            return {"success": False, "message": "No command provided"}

        action = command.get("action")
        target = command.get("target")

        try:
            if action == "open_app":
                return self._open_app(target)

            elif action == "close_app":
                return self._close_app(target)

            elif action == "system":
                if callable(target):
                    return target()
                return {"success": False, "message": "Invalid system command"}

            elif action == "file":
                detail = command.get("detail", {})
                return {"success": True, "message": detail.get("description", "Done")}

            elif action == "browser":
                return self._open_url(target)

            elif action == "window":
                return self._window_control(target)

            else:
                return {"success": False, "message": f"Unknown action: {action}"}

        except Exception as e:
            logger.error(f"PC command error ({action}/{target}): {e}")
            return {"success": False, "message": f"Error: {str(e)}"}

    # ─── App Control ─────────────────────────────────────────

    def _resolve_app_name(self, name: str) -> Optional[str]:
        """Resolve a human app name to an executable or path."""
        name_lower = name.lower().strip()

        # Direct match in our dictionary
        if name_lower in APP_PATHS:
            return APP_PATHS[name_lower]

        # Fuzzy match
        for key, path in APP_PATHS.items():
            if key in name_lower or name_lower in key:
                return path

        # Assume it's an executable name
        return name_lower

    def _open_app(self, app_path: str) -> dict:
        """Open an application."""
        try:
            if app_path.startswith("ms-") or app_path.endswith(":"):
                # Windows protocol handler
                os.startfile(app_path)
            else:
                subprocess.Popen(app_path, shell=True)

            app_name = os.path.basename(app_path).replace(".exe", "").title()
            logger.info(f"Opened app: {app_path}")
            return {"success": True, "message": f"Opening {app_name}"}

        except Exception as e:
            logger.error(f"Failed to open {app_path}: {e}")
            return {"success": False, "message": f"Couldn't open {app_path}. It might not be installed."}

    def _close_app(self, app_name: str) -> dict:
        """Close an application by killing its process."""
        try:
            # Get the process name from the path
            proc_name = os.path.basename(app_name).replace(".exe", "")

            if psutil:
                closed = 0
                for proc in psutil.process_iter(['name']):
                    try:
                        if proc_name.lower() in proc.info['name'].lower():
                            proc.terminate()
                            closed += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue

                if closed > 0:
                    return {"success": True, "message": f"Closed {proc_name}"}
                else:
                    return {"success": False, "message": f"{proc_name} is not running"}
            else:
                # Fallback: use taskkill
                subprocess.run(
                    ["taskkill", "/F", "/IM", f"{proc_name}.exe"],
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                return {"success": True, "message": f"Tried to close {proc_name}"}

        except Exception as e:
            logger.error(f"Failed to close {app_name}: {e}")
            return {"success": False, "message": f"Couldn't close {app_name}: {str(e)}"}

    # ─── System Control ──────────────────────────────────────

    def _cmd_screenshot(self) -> dict:
        """Take a screenshot and save to Desktop."""
        try:
            if pyautogui is None:
                return {"success": False, "message": "Screenshot module not available"}

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(DESKTOP, f"sage_screenshot_{timestamp}.png")

            screenshot = pyautogui.screenshot()
            screenshot.save(filename, "PNG")

            logger.info(f"Screenshot saved: {filename}")
            return {
                "success": True,
                "message": f"Screenshot saved to Desktop as {os.path.basename(filename)}",
            }

        except Exception as e:
            logger.error(f"Screenshot error: {e}")
            return {"success": False, "message": f"Screenshot failed: {str(e)}"}

    def _cmd_time(self) -> dict:
        """Return the current time."""
        now = datetime.now()
        time_str = now.strftime("%I:%M %p")
        return {"success": True, "message": f"It's {time_str}"}

    def _cmd_date(self) -> dict:
        """Return the current date."""
        now = datetime.now()
        date_str = now.strftime("%A, %B %d, %Y")
        return {"success": True, "message": f"Today is {date_str}"}

    def _cmd_battery(self) -> dict:
        """Check battery status."""
        try:
            if psutil is None:
                return {"success": False, "message": "Battery module not available"}

            battery = psutil.sensors_battery()
            if battery is None:
                return {"success": False, "message": "No battery detected — this might be a desktop PC"}

            pct = battery.percent
            charging = battery.power_plugged
            status = "and charging" if charging else f"at {pct} percent"
            return {
                "success": True,
                "message": f"Battery is at {pct} percent {'and charging' if charging else ''}",
            }

        except Exception as e:
            logger.error(f"Battery check error: {e}")
            return {"success": False, "message": "Could not check battery status"}

    def _cmd_volume_up(self) -> dict:
        """Increase system volume."""
        return self._adjust_volume(5)

    def _cmd_volume_down(self) -> dict:
        """Decrease system volume."""
        return self._adjust_volume(-5)

    def _cmd_mute(self) -> dict:
        """Mute system volume."""
        return self._set_mute(True)

    def _cmd_unmute(self) -> dict:
        """Unmute system volume."""
        return self._set_mute(False)

    def _adjust_volume(self, delta: int) -> dict:
        """Adjust volume by delta percentage."""
        try:
            if self._volume_api is None:
                # Fallback: use Windows hotkey
                if pyautogui:
                    for _ in range(abs(delta) // 2):
                        pyautogui.press('volumeup' if delta > 0 else 'volumedown')
                    return {"success": True, "message": f"Volume adjusted"}
                return {"success": False, "message": "Volume control not available"}

            current = self._volume_api.GetMasterVolumeLevelScalar()
            new_vol = max(0.0, min(1.0, current + delta / 100.0))
            self._volume_api.SetMasterVolumeLevelScalar(new_vol, None)
            pct = int(new_vol * 100)
            direction = "increased" if delta > 0 else "decreased"
            return {"success": True, "message": f"Volume {direction} to {pct}%"}

        except Exception as e:
            logger.error(f"Volume adjust error: {e}")
            # Fallback to hotkeys
            try:
                if pyautogui:
                    for _ in range(abs(delta) // 2):
                        pyautogui.press('volumeup' if delta > 0 else 'volumedown')
                    return {"success": True, "message": "Volume adjusted via hotkey"}
            except Exception:
                pass
            return {"success": False, "message": "Could not adjust volume"}

    def _set_mute(self, mute: bool) -> dict:
        """Mute or unmute system volume."""
        try:
            if self._volume_api is None:
                if pyautogui:
                    pyautogui.press('volumemute')
                    return {"success": True, "message": "Volume muted" if mute else "Volume unmuted"}
                return {"success": False, "message": "Volume control not available"}

            self._volume_api.SetMute(mute, None)
            return {"success": True, "message": "Volume muted" if mute else "Volume unmuted"}

        except Exception as e:
            logger.error(f"Mute error: {e}")
            try:
                if pyautogui:
                    pyautogui.press('volumemute')
                    return {"success": True, "message": "Volume toggled via hotkey"}
            except Exception:
                pass
            return {"success": False, "message": "Could not toggle mute"}

    def _cmd_shutdown(self) -> dict:
        """Shutdown PC (requires confirmation — just returns a message)."""
        return {
            "success": True,
            "message": "CONFIRM_REQUIRED",
            "confirm_action": "_execute_shutdown",
            "confirm_text": "Are you sure you want to shut down? Say 'yes' to confirm.",
        }

    def _cmd_restart(self) -> dict:
        """Restart PC (requires confirmation)."""
        return {
            "success": True,
            "message": "CONFIRM_REQUIRED",
            "confirm_action": "_execute_restart",
            "confirm_text": "Are you sure you want to restart? Say 'yes' to confirm.",
        }

    def _cmd_lock(self) -> dict:
        """Lock the computer."""
        try:
            subprocess.run(
                ["rundll32.exe", "user32.dll,LockWorkStation"],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return {"success": True, "message": "Locking the computer now"}
        except Exception as e:
            logger.error(f"Lock error: {e}")
            return {"success": False, "message": "Could not lock the computer"}

    def _cmd_sleep(self) -> dict:
        """Put computer to sleep (requires confirmation)."""
        return {
            "success": True,
            "message": "CONFIRM_REQUIRED",
            "confirm_action": "_execute_sleep",
            "confirm_text": "Are you sure you want to sleep? Say 'yes' to confirm.",
        }

    def _cmd_recycle_bin(self) -> dict:
        """Empty the Recycle Bin."""
        try:
            # PowerShell command to empty recycle bin
            subprocess.run(
                [
                    "powershell", "-Command",
                    "Clear-RecycleBin -Force"
                ],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=10,
            )
            return {"success": True, "message": "Recycle bin emptied"}
        except Exception as e:
            logger.error(f"Recycle bin error: {e}")
            return {"success": False, "message": "Could not empty the Recycle Bin"}

    # ─── Dangerous Actions (confirmed) ───────────────────────

    def _execute_shutdown(self) -> dict:
        """Actually shut down the PC."""
        try:
            subprocess.run(
                ["shutdown", "/s", "/t", "0"],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return {"success": True, "message": "Shutting down now"}
        except Exception as e:
            return {"success": False, "message": f"Shutdown failed: {e}"}

    def _execute_restart(self) -> dict:
        """Actually restart the PC."""
        try:
            subprocess.run(
                ["shutdown", "/r", "/t", "0"],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return {"success": True, "message": "Restarting now"}
        except Exception as e:
            return {"success": False, "message": f"Restart failed: {e}"}

    def _execute_sleep(self) -> dict:
        """Actually put PC to sleep."""
        try:
            subprocess.run(
                ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return {"success": True, "message": "Going to sleep"}
        except Exception as e:
            return {"success": False, "message": f"Sleep failed: {e}"}

    # ─── File Control ────────────────────────────────────────

    def _open_folder(self, path: str, name: str) -> dict:
        """Open a folder in File Explorer."""
        try:
            if os.path.exists(path):
                os.startfile(path)
                return {"success": True, "description": f"Opening {name} folder"}
            else:
                return {"success": False, "description": f"{name} folder not found at {path}"}
        except Exception as e:
            return {"success": False, "description": f"Error opening {name}: {e}"}

    def _create_note(self) -> dict:
        """Create a text note on the Desktop."""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(DESKTOP, f"sage_note_{timestamp}.txt")

            with open(filename, "w", encoding="utf-8") as f:
                f.write(f"SAGE Note — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")

            os.startfile(filename)  # Open in default text editor
            return {"success": True, "description": f"Created new note on Desktop"}

        except Exception as e:
            return {"success": False, "description": f"Error creating note: {e}"}

    # ─── Browser Control ─────────────────────────────────────

    def _open_url(self, url: str) -> dict:
        """Open a URL in the default browser."""
        try:
            os.startfile(url)
            site_name = url.replace("https://", "").replace("http://", "").split("/")[0]
            logger.info(f"Opened URL: {url}")
            return {"success": True, "message": f"Opening {site_name}"}
        except Exception as e:
            logger.error(f"URL open error: {e}")
            return {"success": False, "message": f"Couldn't open URL: {str(e)}"}

    # ─── Window Control ──────────────────────────────────────

    def _window_control(self, action: str) -> dict:
        """Control window states using keyboard shortcuts."""
        try:
            if pyautogui is None:
                return {"success": False, "message": "Window control not available"}

            if action == "minimize_all":
                # Win+D = show desktop
                pyautogui.hotkey('win', 'd')
                return {"success": True, "message": "Minimized all windows"}

            elif action == "maximize":
                # Win+Up = maximize
                pyautogui.hotkey('win', 'up')
                return {"success": True, "message": "Maximized current window"}

            elif action == "close":
                # Alt+F4 = close window
                pyautogui.hotkey('alt', 'f4')
                return {"success": True, "message": "Closed current window"}

            else:
                return {"success": False, "message": f"Unknown window action: {action}"}

        except Exception as e:
            logger.error(f"Window control error: {e}")
            return {"success": False, "message": f"Window control failed: {str(e)}"}

"""
SAGE 2.0 — Calendar Control Module (Google Calendar API)
=========================================================
Manages Google Calendar via Google API with OAuth2.

Features:
  - Today's schedule, tomorrow's schedule, this week
  - Next upcoming event
  - Add event / add reminder
  - Cancel event
  - Check availability ("am I free at 3pm?")
  - Natural date parsing (dateparser)
  - Background thread checks every 30 min, alerts 10 min before events
  - Daily briefing integration
  - Graceful degradation if not configured
"""

import os
import json
import logging
import threading
import time
from datetime import datetime, timedelta
from typing import List, Optional, Callable

try:
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    _google_available = True
except ImportError:
    _google_available = False

try:
    import dateparser
    _dateparser_available = True
except ImportError:
    _dateparser_available = False

logger = logging.getLogger("sage.calendar_control")

# ─── Constants ───────────────────────────────────────────────
TOKEN_FILE = "token_calendar.pickle"
CREDENTIALS_FILE = "credentials.json"
DEFAULT_CHECK_INTERVAL = 30 * 60  # 30 minutes in seconds
ALERT_BEFORE_MINUTES = 10
MAX_EVENTS = 25


class CalendarControl:
    """
    Google Calendar management.
    
    Usage:
        cal = CalendarControl(config_dir="config")
        if cal.is_available():
            events = cal.get_today_events()
            cal.add_event("Dentist appointment", "Tomorrow at 3pm", duration_hours=1)
            is_free = cal.is_free_at("next Monday at 10am")
    """

    def __init__(self, config_dir: str = None,
                 check_interval: int = DEFAULT_CHECK_INTERVAL):
        """
        Initialize calendar control.
        
        Args:
            config_dir: Directory containing credentials.json
            check_interval: Seconds between background checks for upcoming events
        """
        if config_dir is None:
            config_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "config"
            )

        self._config_dir = config_dir
        self._credentials_path = os.path.join(config_dir, CREDENTIALS_FILE)
        self._token_path = os.path.join(config_dir, TOKEN_FILE)
        self._service = None
        self._available = False
        self._check_interval = check_interval
        self._timezone = None

        # Alert callback — called when an event is about to start
        self._alert_callback = None

        # Background checker
        self._alert_thread = None
        self._running = False
        self._alerted_events = set()  # Track already-alerted event IDs

        # Authenticate
        self._authenticate()

        # Get timezone
        if self._available:
            self._detect_timezone()

        logger.info(f"CalendarControl initialized — available: {self._available}")

    def is_available(self) -> bool:
        """Check if Calendar API is available."""
        return self._available and self._service is not None

    # ─── Authentication ──────────────────────────────────────

    def _authenticate(self):
        """Authenticate with Google Calendar API."""
        if not _google_available:
            logger.warning("Google API libraries not installed")
            return

        if not os.path.exists(self._credentials_path):
            logger.warning(f"Credentials file not found: {self._credentials_path}")
            return

        creds = None

        # Load existing token
        if os.path.exists(self._token_path):
            try:
                with open(self._token_path, "rb") as f:
                    import pickle
                    creds = pickle.load(f)
            except Exception as e:
                logger.warning(f"Failed to load token: {e}")
                creds = None

        # Refresh or get new credentials
        if creds is None or not creds.valid:
            try:
                if creds and creds.expired and creds.refresh_token:
                    logger.info("Refreshing expired Calendar token...")
                    creds.refresh(Request())
                    with open(self._token_path, "wb") as f:
                        import pickle
                        pickle.dump(creds, f)
                    logger.info("Token refreshed and saved")
                else:
                    logger.warning("Full OAuth flow needed. Run authenticate_gmail.py to set up.")
                    return
            except Exception as e:
                logger.error(f"Token refresh failed: {e}")
                return

        # Build the Calendar service
        try:
            self._service = build("calendar", "v3", credentials=creds)
            self._available = True
            logger.info("Google Calendar authenticated")
        except Exception as e:
            logger.error(f"Failed to build Calendar service: {e}")
            self._service = None
            self._available = False

    def _detect_timezone(self):
        """Detect user's timezone from primary calendar."""
        try:
            cal = self._service.calendars().get(calendarId="primary").execute()
            self._timezone = cal.get("timeZone", "UTC")
            logger.info(f"Calendar timezone: {self._timezone}")
        except Exception as e:
            logger.warning(f"Could not detect timezone: {e}")
            self._timezone = "UTC"

    def needs_setup(self) -> bool:
        """Check if user needs to set up Calendar OAuth."""
        return not os.path.exists(self._credentials_path) or not self._available

    # ─── Event Retrieval ─────────────────────────────────────

    def _format_event(self, event: dict) -> dict:
        """Format a Calendar event for display."""
        start = event.get("start", {})
        end = event.get("end", {})

        start_dt = start.get("dateTime")
        if start_dt:
            start_dt = datetime.fromisoformat(start_dt.replace("Z", "+00:00"))
        else:
            # All-day event
            start_dt = datetime.fromisoformat(start.get("date", ""))

        end_dt = end.get("dateTime")
        if end_dt:
            end_dt = datetime.fromisoformat(end_dt.replace("Z", "+00:00"))
        else:
            end_dt = datetime.fromisoformat(end.get("date", ""))

        return {
            "id": event.get("id", ""),
            "summary": event.get("summary", "(No title)"),
            "start": start_dt,
            "end": end_dt,
            "location": event.get("location", ""),
            "description": event.get("description", ""),
            "is_all_day": "date" in start and "dateTime" not in start,
        }

    def get_events(self, start_time: datetime, end_time: datetime,
                   limit: int = MAX_EVENTS) -> List[dict]:
        """
        Get events between two datetimes.
        
        Args:
            start_time: Start of range
            end_time: End of range
            limit: Max events to return
            
        Returns:
            List of formatted event dicts
        """
        if not self._available:
            return []

        try:
            events_result = self._service.events().list(
                calendarId="primary",
                timeMin=start_time.isoformat() + "Z",
                timeMax=end_time.isoformat() + "Z",
                singleEvents=True,
                orderBy="startTime",
                maxResults=limit,
            ).execute()

            events = events_result.get("items", [])
            formatted = [self._format_event(e) for e in events]
            logger.info(f"Found {len(formatted)} events")
            return formatted

        except Exception as e:
            logger.error(f"Error getting events: {e}")
            return []

    def get_today_events(self) -> List[dict]:
        """Get all events for today."""
        now = datetime.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = now.replace(hour=23, minute=59, second=59, microsecond=0)
        return self.get_events(start, end)

    def get_tomorrow_events(self) -> List[dict]:
        """Get all events for tomorrow."""
        tomorrow = datetime.now() + timedelta(days=1)
        start = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
        end = tomorrow.replace(hour=23, minute=59, second=59, microsecond=0)
        return self.get_events(start, end)

    def get_week_events(self) -> List[dict]:
        """Get events for the rest of this week (today through Sunday)."""
        now = datetime.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        # Days until Sunday
        days_until_sunday = 6 - now.weekday()
        end = now + timedelta(days=days_until_sunday)
        end = end.replace(hour=23, minute=59, second=59, microsecond=0)
        return self.get_events(start, end)

    def get_next_event(self) -> Optional[dict]:
        """Get the very next upcoming event."""
        now = datetime.now()
        end = now + timedelta(hours=24)
        events = self.get_events(now, end, limit=1)
        return events[0] if events else None

    def is_free_at(self, time_str: str) -> dict:
        """
        Check if the user is free at a given time.
        Uses dateparser for natural language ("tomorrow at 3pm", "next Monday at 10am").
        
        Args:
            time_str: Natural language time description
            
        Returns:
            Dict with: is_free (bool), time (str), events (list)
        """
        if not _dateparser_available:
            return {"is_free": True, "time": time_str, "events": [], "error": "dateparser not available"}

        parsed = dateparser.parse(time_str, settings={"PREFER_DATES_FROM": "future"})
        if not parsed:
            return {"is_free": True, "time": time_str, "events": [], "error": f"Could not understand: {time_str}"}

        # Check a 1-hour window around the requested time
        start = parsed - timedelta(minutes=15)
        end = parsed + timedelta(hours=1, minutes=15)

        events = self.get_events(start, end)

        time_display = parsed.strftime("%I:%M %p on %A")

        if events:
            return {
                "is_free": False,
                "time": time_display,
                "events": events,
                "error": None,
            }
        else:
            return {
                "is_free": True,
                "time": time_display,
                "events": [],
                "error": None,
            }

    # ─── Event Management ────────────────────────────────────

    def add_event(self, title: str, time_str: str,
                  duration_hours: float = 1.0,
                  description: str = "",
                  location: str = "",
                  reminder_minutes: int = 10) -> bool:
        """
        Create a calendar event.
        
        Args:
            title: Event title
            time_str: Natural language time ("tomorrow at 3pm")
            duration_hours: Event duration in hours
            description: Event description
            location: Event location
            reminder_minutes: Minutes before to alert
            
        Returns:
            bool: True if created
        """
        if not self._available:
            return False

        if not _dateparser_available:
            logger.error("dateparser not available")
            return False

        parsed = dateparser.parse(time_str, settings={"PREFER_DATES_FROM": "future"})
        if not parsed:
            logger.error(f"Could not parse time: {time_str}")
            return False

        end_time = parsed + timedelta(hours=duration_hours)

        event_body = {
            "summary": title,
            "description": description,
            "location": location,
            "start": {
                "dateTime": parsed.isoformat(),
                "timeZone": self._timezone,
            },
            "end": {
                "dateTime": end_time.isoformat(),
                "timeZone": self._timezone,
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "popup", "minutes": reminder_minutes},
                ],
            },
        }

        try:
            self._service.events().insert(
                calendarId="primary",
                body=event_body,
            ).execute()

            time_display = parsed.strftime("%I:%M %p on %A, %B %d")
            logger.info(f"Event created: '{title}' at {time_display}")
            return True

        except Exception as e:
            logger.error(f"Error creating event: {e}")
            return False

    def add_reminder(self, title: str, time_str: str,
                     minutes_before: int = 15) -> bool:
        """
        Add a reminder (event with popup notification).
        """
        return self.add_event(
            title=f"Reminder: {title}",
            time_str=time_str,
            duration_hours=0.25,  # 15 minutes
            reminder_minutes=minutes_before,
        )

    def cancel_event(self, event_id: str) -> bool:
        """
        Delete a calendar event by ID.
        
        Args:
            event_id: Google Calendar event ID
            
        Returns:
            bool: True if deleted
        """
        if not self._available:
            return False

        try:
            self._service.events().delete(
                calendarId="primary",
                eventId=event_id,
            ).execute()
            logger.info(f"Event deleted: {event_id}")
            return True
        except Exception as e:
            logger.error(f"Error deleting event: {e}")
            return False

    def cancel_event_by_title(self, title: str, date_str: str = "today") -> bool:
        """
        Cancel an event by its title and date.
        
        Args:
            title: Event title (partial match)
            date_str: Date to look on ("today", "tomorrow", etc.)
            
        Returns:
            bool: True if found and deleted
        """
        if not self._available:
            return False

        # Get events for the specified date
        if not _dateparser_available:
            return False

        if date_str.lower() == "today":
            now = datetime.now()
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end = now.replace(hour=23, minute=59, second=59, microsecond=0)
        elif date_str.lower() == "tomorrow":
            tomorrow = datetime.now() + timedelta(days=1)
            start = tomorrow.replace(hour=0, minute=0, second=0, microsecond=0)
            end = tomorrow.replace(hour=23, minute=59, second=59, microsecond=0)
        else:
            parsed = dateparser.parse(date_str)
            if not parsed:
                return False
            start = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
            end = parsed.replace(hour=23, minute=59, second=59, microsecond=0)

        events = self.get_events(start, end)

        for event in events:
            if title.lower() in event.get("summary", "").lower():
                return self.cancel_event(event["id"])

        logger.warning(f"No event found matching '{title}' on {date_str}")
        return False

    # ─── Background Event Checker ────────────────────────────

    def start_alert_checker(self, callback: Callable[[dict], None]):
        """
        Start background thread that checks for upcoming events.
        Calls the callback when an event is about to start.
        
        Args:
            callback: Called with event dict when alert is due
        """
        self._alert_callback = callback
        self._running = True

        self._alert_thread = threading.Thread(
            target=self._alert_checker_loop,
            daemon=True,
            name="Calendar-AlertChecker"
        )
        self._alert_thread.start()
        logger.info("Calendar alert checker started")

    def _alert_checker_loop(self):
        """Background loop that checks for upcoming events."""
        while self._running:
            try:
                if not self._available:
                    time.sleep(60)
                    continue

                now = datetime.now()
                alert_window_end = now + timedelta(minutes=ALERT_BEFORE_MINUTES + 5)

                events = self.get_events(now, alert_window_end, limit=10)

                for event in events:
                    event_id = event.get("id", "")
                    if event_id in self._alerted_events:
                        continue  # Already alerted

                    # Check if event starts within alert window
                    start_dt = event.get("start")
                    if start_dt:
                        time_until = start_dt - now
                        minutes_until = time_until.total_seconds() / 60

                        if 0 <= minutes_until <= ALERT_BEFORE_MINUTES + 5:
                            # Alert the user
                            if self._alert_callback:
                                try:
                                    self._alert_callback(event)
                                except Exception as e:
                                    logger.error(f"Alert callback error: {e}")

                            self._alerted_events.add(event_id)
                            logger.info(f"Alert: '{event['summary']}' starts in {minutes_until:.0f} min")

                # Clean old alerted event IDs (keep last 100)
                if len(self._alerted_events) > 100:
                    # Clear half
                    to_remove = list(self._alerted_events)[:50]
                    for eid in to_remove:
                        self._alerted_events.discard(eid)

            except Exception as e:
                logger.error(f"Alert checker error: {e}")

            time.sleep(self._check_interval)

    def stop_alert_checker(self):
        """Stop the background alert checker."""
        self._running = False
        if self._alert_thread and self._alert_thread.is_alive():
            self._alert_thread.join(timeout=5)
        logger.info("Calendar alert checker stopped")

    # ─── Startup Summary ─────────────────────────────────────

    def get_daily_briefing(self) -> str:
        """
        Get a calendar summary for the daily briefing.
        
        Returns:
            String describing today's schedule
        """
        if not self._available:
            return "Calendar not set up. I can manage your schedule if you configure Google Calendar."

        events = self.get_today_events()

        if not events:
            return "No events on your calendar today — you're free."

        summary_parts = [f"You have {len(events)} event{'s' if len(events) > 1 else ''} today:"]
        for event in events:
            start = event.get("start")
            if start:
                time_str = start.strftime("%I:%M %p")
                location = f" at {event['location']}" if event.get("location") else ""
                summary_parts.append(f"  {time_str} — {event['summary']}{location}")

        return "\n".join(summary_parts)

    # ─── Formatting Helpers ──────────────────────────────────

    @staticmethod
    def format_events_list(events: List[dict]) -> str:
        """Format a list of events into readable text."""
        if not events:
            return "No events found."

        lines = []
        for event in events:
            start = event.get("start")
            if start:
                time_str = start.strftime("%I:%M %p")
            else:
                time_str = "All day"

            location = f" — {event['location']}" if event.get("location") else ""
            lines.append(f"{time_str}: {event['summary']}{location}")

        return "\n".join(lines)

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Stop background thread and clean up."""
        self.stop_alert_checker()
        self._service = None
        self._available = False
        logger.info("CalendarControl cleanup complete")

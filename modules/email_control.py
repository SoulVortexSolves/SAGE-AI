"""
SAGE 2.0 — Email Control Module (Gmail API)
============================================
Reads, sends, and manages Gmail via Google API with OAuth2.

Features:
  - Check unread emails count
  - Read emails (latest, from specific sender, search)
  - Send emails
  - Reply to emails
  - Delete emails
  - Auto-report unread count on startup
  - Handles token expiry and auto-refresh
  - Graceful degradation if not configured
"""

import os
import json
import base64
import logging
import threading
from datetime import datetime
from typing import List, Optional, Dict
from email.mime.text import MIMEText

try:
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    _google_available = True
except ImportError:
    _google_available = False

logger = logging.getLogger("sage.email_control")

# ─── Constants ───────────────────────────────────────────────
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]
TOKEN_FILE = "token_gmail.pickle"
CREDENTIALS_FILE = "credentials.json"
MAX_EMAILS = 10  # Max emails to return in a single query


class EmailControl:
    """
    Gmail management via Google API.
    
    Usage:
        email = EmailControl(config_dir="config")
        if email.is_available():
            unread = email.get_unread_count()
            emails = email.get_emails(limit=5)
            email.send_email("someone@email.com", "Subject", "Body")
    """

    def __init__(self, config_dir: str = None):
        """
        Initialize email control.
        
        Args:
            config_dir: Directory containing credentials.json and token file.
                       Defaults to config/ in the project root.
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
        self._user_email = ""

        # Authenticate on init
        self._authenticate()

        logger.info(f"EmailControl initialized — available: {self._available}")

    def is_available(self) -> bool:
        """Check if Gmail API is available and authenticated."""
        return self._available and self._service is not None

    # ─── Authentication ──────────────────────────────────────

    def _authenticate(self):
        """Authenticate with Gmail API using OAuth2."""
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
                    logger.info("Refreshing expired Gmail token...")
                    creds.refresh(Request())
                    # Save refreshed token
                    with open(self._token_path, "wb") as f:
                        import pickle
                        pickle.dump(creds, f)
                    logger.info("Token refreshed and saved")
                else:
                    # Need full OAuth flow — cannot do this automatically
                    logger.warning("Full OAuth flow needed. Run authenticate_gmail.py to set up.")
                    return
            except Exception as e:
                logger.error(f"Token refresh failed: {e}")
                return

        # Build the Gmail service
        try:
            self._service = build("gmail", "v1", credentials=creds)
            self._available = True

            # Get user's email
            profile = self._service.users().getProfile(userId="me").execute()
            self._user_email = profile.get("emailAddress", "")
            logger.info(f"Gmail authenticated as: {self._user_email}")

        except Exception as e:
            logger.error(f"Failed to build Gmail service: {e}")
            self._service = None
            self._available = False

    def needs_setup(self) -> bool:
        """Check if user needs to set up Gmail OAuth."""
        return not os.path.exists(self._credentials_path) or not self._available

    def get_setup_instructions(self) -> str:
        """Return instructions for setting up Gmail API."""
        return (
            "To set up Gmail with SAGE:\n"
            "1. Go to https://console.cloud.google.com/\n"
            "2. Create a new project (or use existing one)\n"
            "3. Enable the Gmail API\n"
            "4. Create OAuth 2.0 credentials (Desktop app type)\n"
            "5. Download the JSON file\n"
            "6. Save it as credentials.json in the config/ folder\n"
            "7. Run: python authenticate_gmail.py\n"
            "8. Follow the browser prompts to authorize access\n"
            "9. SAGE will automatically use the saved token"
        )

    # ─── Email Operations ────────────────────────────────────

    def get_unread_count(self) -> int:
        """
        Get the number of unread emails in inbox.
        
        Returns:
            int: Count of unread emails, or -1 if unavailable
        """
        if not self._available:
            return -1

        try:
            results = self._service.users().labels().get(
                userId="me", id="INBOX"
            ).execute()
            unread = results.get("threadsUnread", 0)
            logger.info(f"Unread emails: {unread}")
            return unread
        except Exception as e:
            logger.error(f"Error getting unread count: {e}")
            return -1

    def get_emails(self, limit: int = MAX_EMAILS, query: str = "",
                   from_sender: str = "") -> List[dict]:
        """
        Get recent emails from inbox.
        
        Args:
            limit: Number of emails to retrieve
            query: Gmail search query (e.g. "is:unread", "from:boss")
            from_sender: Filter by sender name/email
            
        Returns:
            List of email dicts with: id, subject, sender, date, snippet
        """
        if not self._available:
            return []

        try:
            # Build search query
            gmail_query = "in:inbox "
            if query:
                gmail_query += query
            if from_sender:
                gmail_query += f" from:{from_sender}"

            # Get message list
            results = self._service.users().messages().list(
                userId="me",
                q=gmail_query.strip(),
                maxResults=limit,
            ).execute()

            messages = results.get("messages", [])
            if not messages:
                logger.info("No emails found")
                return []

            # Get full details for each message
            emails = []
            for msg in messages:
                email_data = self._get_message_detail(msg["id"])
                if email_data:
                    emails.append(email_data)

            logger.info(f"Retrieved {len(emails)} emails")
            return emails

        except Exception as e:
            logger.error(f"Error getting emails: {e}")
            return []

    def _get_message_detail(self, message_id: str) -> Optional[dict]:
        """Get full details of a single email."""
        try:
            msg = self._service.users().messages().get(
                userId="me", id=message_id, format="metadata",
                metadataHeaders=["From", "Subject", "Date"]
            ).execute()

            headers = msg.get("payload", {}).get("headers", [])
            email_data = {
                "id": message_id,
                "subject": "",
                "sender": "",
                "date": "",
                "snippet": msg.get("snippet", ""),
            }

            for header in headers:
                name = header.get("name", "")
                if name == "Subject":
                    email_data["subject"] = header.get("value", "")
                elif name == "From":
                    email_data["sender"] = header.get("value", "")
                elif name == "Date":
                    email_data["date"] = header.get("value", "")

            return email_data

        except Exception as e:
            logger.error(f"Error getting message detail: {e}")
            return None

    def read_email(self, message_id: str) -> Optional[dict]:
        """
        Read the full content of an email.
        
        Args:
            message_id: Gmail message ID
            
        Returns:
            Dict with full email content, or None
        """
        if not self._available:
            return None

        try:
            msg = self._service.users().messages().get(
                userId="me", id=message_id, format="full"
            ).execute()

            # Extract headers
            headers = msg.get("payload", {}).get("headers", [])
            email_data = {
                "id": message_id,
                "subject": "",
                "sender": "",
                "to": "",
                "date": "",
                "body": "",
            }

            for header in headers:
                name = header.get("name", "")
                if name == "Subject":
                    email_data["subject"] = header.get("value", "")
                elif name == "From":
                    email_data["sender"] = header.get("value", "")
                elif name == "To":
                    email_data["to"] = header.get("value", "")
                elif name == "Date":
                    email_data["date"] = header.get("value", "")

            # Extract body text
            email_data["body"] = self._extract_body(msg.get("payload", {}))

            return email_data

        except Exception as e:
            logger.error(f"Error reading email: {e}")
            return None

    def _extract_body(self, payload: dict) -> str:
        """Extract plain text body from email payload."""
        if payload.get("mimeType") == "text/plain":
            data = payload.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

        # Check parts for multipart emails
        for part in payload.get("parts", []):
            if part.get("mimeType") == "text/plain":
                data = part.get("body", {}).get("data", "")
                if data:
                    return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

        # If no plain text, try HTML
        for part in payload.get("parts", []):
            if part.get("mimeType") == "text/html":
                data = part.get("body", {}).get("data", "")
                if data:
                    html = base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
                    # Strip HTML tags (simple approach)
                    import re
                    return re.sub(r"<[^>]+>", "", html)

        return "[No text content]"

    def send_email(self, to: str, subject: str, body: str) -> bool:
        """
        Send an email.
        
        Args:
            to: Recipient email address
            subject: Email subject
            body: Email body text
            
        Returns:
            bool: True if sent successfully
        """
        if not self._available:
            logger.warning("Cannot send email — not authenticated")
            return False

        try:
            message = MIMEText(body)
            message["to"] = to
            message["subject"] = subject
            message["from"] = self._user_email

            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

            self._service.users().messages().send(
                userId="me",
                body={"raw": raw}
            ).execute()

            logger.info(f"Email sent to: {to}")
            return True

        except Exception as e:
            logger.error(f"Error sending email: {e}")
            return False

    def reply_to_email(self, message_id: str, reply_body: str) -> bool:
        """
        Reply to an email.
        
        Args:
            message_id: Original email ID
            reply_body: Reply text
            
        Returns:
            bool: True if reply sent
        """
        if not self._available:
            return False

        try:
            # Get original email
            original = self.read_email(message_id)
            if not original:
                return False

            subject = original.get("subject", "")
            if not subject.startswith("Re: "):
                subject = f"Re: {subject}"

            return self.send_email(
                to=original.get("sender", ""),
                subject=subject,
                body=reply_body,
            )

        except Exception as e:
            logger.error(f"Error replying to email: {e}")
            return False

    def delete_email(self, message_id: str) -> bool:
        """
        Delete (trash) an email.
        
        Args:
            message_id: Gmail message ID
            
        Returns:
            bool: True if deleted
        """
        if not self._available:
            return False

        try:
            self._service.users().messages().trash(
                userId="me", id=message_id
            ).execute()
            logger.info(f"Email trashed: {message_id}")
            return True
        except Exception as e:
            logger.error(f"Error deleting email: {e}")
            return False

    def search_emails(self, query: str, limit: int = MAX_EMAILS) -> List[dict]:
        """
        Search emails with a Gmail query.
        
        Args:
            query: Gmail search query
            limit: Max results
            
        Returns:
            List of email dicts
        """
        return self.get_emails(limit=limit, query=query)

    # ─── Startup Summary ─────────────────────────────────────

    def get_startup_summary(self) -> str:
        """
        Get a brief summary for the morning briefing.
        
        Returns:
            String like "You have 5 unread emails"
        """
        if not self._available:
            return "Email not set up. I can check your Gmail if you configure it."

        unread = self.get_unread_count()
        if unread == -1:
            return "I couldn't check your email right now."

        if unread == 0:
            return "No unread emails — your inbox is clean."
        elif unread == 1:
            return "You have 1 unread email."
        else:
            return f"You have {unread} unread emails."

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Clean up resources."""
        self._service = None
        self._available = False
        logger.info("EmailControl cleanup complete")

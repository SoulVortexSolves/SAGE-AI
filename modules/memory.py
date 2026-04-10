"""
SAGE 2.0 — Long-Term Memory Module (SQLite3)
==============================================
Stores and retrieves persistent memory across sessions.

Features:
  - Stores facts about the user (name, preferences, etc.)
  - Stores conversation summaries
  - Tracks usage patterns (what times user talks to SAGE)
  - Auto-extracts facts from conversation
  - Full CRUD operations
  - Thread-safe
"""

import sqlite3
import os
import json
import threading
import time
import logging
from datetime import datetime
from typing import List, Optional, Tuple

logger = logging.getLogger("sage.memory")

# ─── Constants ───────────────────────────────────────────────
MAX_CONVERSATIONS = 50    # Max conversation summaries to keep
MAX_DAILY_ENTRIES = 100   # Max daily pattern entries


class Memory:
    """
    Long-term memory system using SQLite3.
    
    Usage:
        mem = Memory(db_path="memory/sage_memory.db")
        mem.save_fact("User prefers dark mode", source="auto")
        facts = mem.get_all_facts()
        mem.save_conversation("Weather query", "User asked about weather...")
        mem.cleanup()
    """

    def __init__(self, db_path: str = None):
        """
        Initialize the memory system.
        
        Args:
            db_path: Path to the SQLite database file.
                     Defaults to memory/sage_memory.db in the project root.
        """
        if db_path is None:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            db_path = os.path.join(project_root, "memory", "sage_memory.db")

        # Ensure directory exists
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

        self._db_path = db_path
        self._lock = threading.Lock()

        # Initialize database
        self._init_db()

        logger.info(f"Memory initialized — database: {db_path}")

    def _get_conn(self) -> sqlite3.Connection:
        """Get a database connection (thread-local)."""
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")  # Better concurrent performance
        conn.execute("PRAGMA synchronous=NORMAL")  # Good balance of speed and safety
        return conn

    def _init_db(self):
        """Create tables if they don't exist."""
        with self._lock:
            conn = self._get_conn()
            try:
                conn.executescript("""
                    -- Facts about the user
                    CREATE TABLE IF NOT EXISTS facts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        fact TEXT NOT NULL,
                        source TEXT DEFAULT 'auto',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(fact)
                    );

                    -- Conversation summaries
                    CREATE TABLE IF NOT EXISTS conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        topic TEXT NOT NULL,
                        summary TEXT,
                        user_message TEXT,
                        sage_response TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );

                    -- Daily usage patterns
                    CREATE TABLE IF NOT EXISTS daily_patterns (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        hour INTEGER NOT NULL,
                        day_of_week TEXT NOT NULL,
                        count INTEGER DEFAULT 1,
                        UNIQUE(hour, day_of_week)
                    );

                    -- Key-value store for general settings/state
                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT
                    );
                """)
                conn.commit()
                logger.info("Database tables initialized")
            finally:
                conn.close()

    # ─── Facts (CRUD) ────────────────────────────────────────

    def save_fact(self, fact: str, source: str = "auto") -> bool:
        """
        Save a fact to memory. If it already exists, just update the timestamp.
        
        Args:
            fact: The fact to remember
            source: How it was learned — "auto", "manual", "extracted"
            
        Returns:
            bool: True if saved successfully
        """
        if not fact or not fact.strip():
            return False

        fact = fact.strip()

        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute(
                        """INSERT INTO facts (fact, source) VALUES (?, ?)
                           ON CONFLICT(fact) DO UPDATE SET 
                           updated_at = CURRENT_TIMESTAMP, source = ?""",
                        (fact, source, source)
                    )
                    conn.commit()
                    logger.debug(f"Fact saved: '{fact}' (source: {source})")
                    return True
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error saving fact: {e}")
            return False

    def get_all_facts(self) -> List[str]:
        """
        Get all stored facts.
        
        Returns:
            List of fact strings
        """
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute(
                        "SELECT fact FROM facts ORDER BY updated_at DESC"
                    )
                    return [row["fact"] for row in cursor.fetchall()]
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error getting facts: {e}")
            return []

    def get_fact_count(self) -> int:
        """Get the total number of stored facts."""
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute("SELECT COUNT(*) as cnt FROM facts")
                    return cursor.fetchone()["cnt"]
                finally:
                    conn.close()
        except Exception:
            return 0

    def delete_fact(self, fact: str) -> bool:
        """
        Delete a specific fact by partial match.
        
        Args:
            fact: Text to match (partial match OK)
            
        Returns:
            bool: True if something was deleted
        """
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM facts WHERE fact LIKE ?",
                        (f"%{fact}%",)
                    )
                    conn.commit()
                    deleted = cursor.rowcount > 0
                    if deleted:
                        logger.info(f"Fact deleted: '{fact}'")
                    return deleted
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error deleting fact: {e}")
            return False

    def delete_fact_by_id(self, fact_id: int) -> bool:
        """Delete a fact by its database ID."""
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
                    conn.commit()
                    return True
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error deleting fact by ID: {e}")
            return False

    def clear_all_facts(self) -> bool:
        """Delete all facts. Use with caution."""
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute("DELETE FROM facts")
                    conn.commit()
                    logger.warning("All facts cleared")
                    return True
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error clearing facts: {e}")
            return False

    # ─── Conversations ───────────────────────────────────────

    def save_conversation(self, topic: str, summary: str = "",
                          user_message: str = "", sage_response: str = ""):
        """
        Save a conversation summary.
        Automatically prunes old conversations beyond MAX_CONVERSATIONS.
        
        Args:
            topic: Short topic label (e.g. "Weather query")
            summary: Brief summary of the exchange
            user_message: What the user said
            sage_response: What SAGE replied
        """
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute(
                        """INSERT INTO conversations (topic, summary, user_message, sage_response)
                           VALUES (?, ?, ?, ?)""",
                        (topic, summary, user_message, sage_response)
                    )

                    # Prune old conversations
                    conn.execute(
                        """DELETE FROM conversations 
                           WHERE id NOT IN (
                               SELECT id FROM conversations 
                               ORDER BY created_at DESC 
                               LIMIT ?
                           )""",
                        (MAX_CONVERSATIONS,)
                    )

                    conn.commit()
                    logger.debug(f"Conversation saved: '{topic}'")
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error saving conversation: {e}")

    def get_recent_conversations(self, limit: int = 10) -> List[dict]:
        """
        Get recent conversation summaries.
        
        Returns:
            List of dicts with keys: topic, summary, user_message, sage_response, created_at
        """
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute(
                        """SELECT topic, summary, user_message, sage_response, created_at 
                           FROM conversations 
                           ORDER BY created_at DESC 
                           LIMIT ?""",
                        (limit,)
                    )
                    return [dict(row) for row in cursor.fetchall()]
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error getting conversations: {e}")
            return []

    def get_conversation_count(self) -> int:
        """Get total number of stored conversations."""
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute("SELECT COUNT(*) as cnt FROM conversations")
                    return cursor.fetchone()["cnt"]
                finally:
                    conn.close()
        except Exception:
            return 0

    # ─── Daily Patterns ──────────────────────────────────────

    def record_usage(self):
        """
        Record that SAGE was used at the current time.
        Updates the hourly counter for the current day of week.
        """
        try:
            now = datetime.now()
            hour = now.hour
            day = now.strftime("%A")

            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute(
                        """INSERT INTO daily_patterns (hour, day_of_week, count) 
                           VALUES (?, ?, 1)
                           ON CONFLICT(hour, day_of_week) DO UPDATE SET 
                           count = count + 1""",
                        (hour, day)
                    )
                    conn.commit()
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error recording usage: {e}")

    def get_peak_hours(self) -> List[Tuple[int, int]]:
        """
        Get the hours when the user most frequently talks to SAGE.
        
        Returns:
            List of (hour, count) tuples, sorted by count descending
        """
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute(
                        """SELECT hour, SUM(count) as total 
                           FROM daily_patterns 
                           GROUP BY hour 
                           ORDER BY total DESC 
                           LIMIT 5"""
                    )
                    return [(row["hour"], row["total"]) for row in cursor.fetchall()]
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error getting peak hours: {e}")
            return []

    # ─── Settings (Key-Value Store) ──────────────────────────

    def save_setting(self, key: str, value: str):
        """Save a setting."""
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute(
                        """INSERT INTO settings (key, value) VALUES (?, ?)
                           ON CONFLICT(key) DO UPDATE SET value = ?""",
                        (key, value, value)
                    )
                    conn.commit()
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error saving setting: {e}")

    def get_setting(self, key: str, default: str = None) -> Optional[str]:
        """Get a setting value."""
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    cursor = conn.execute(
                        "SELECT value FROM settings WHERE key = ?", (key,)
                    )
                    row = cursor.fetchone()
                    return row["value"] if row else default
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"Error getting setting: {e}")
            return default

    def save_json_setting(self, key: str, value: dict):
        """Save a dict as JSON in the settings table."""
        try:
            self.save_setting(key, json.dumps(value))
        except Exception as e:
            logger.error(f"Error saving JSON setting: {e}")

    def get_json_setting(self, key: str, default: dict = None) -> Optional[dict]:
        """Load a dict from JSON stored in settings."""
        try:
            raw = self.get_setting(key)
            if raw:
                return json.loads(raw)
            return default
        except Exception as e:
            logger.error(f"Error loading JSON setting: {e}")
            return default

    # ─── Export / Import ─────────────────────────────────────

    def export_memory(self) -> dict:
        """
        Export all memory data as a dictionary.
        Useful for backup or transfer.
        """
        return {
            "facts": self.get_all_facts(),
            "conversations": self.get_recent_conversations(limit=MAX_CONVERSATIONS),
            "peak_hours": self.get_peak_hours(),
            "exported_at": datetime.now().isoformat(),
        }

    def import_memory(self, data: dict):
        """
        Import memory data from a dictionary.
        """
        try:
            facts = data.get("facts", [])
            for fact in facts:
                self.save_fact(fact, source="imported")

            conversations = data.get("conversations", [])
            for conv in conversations:
                self.save_conversation(
                    topic=conv.get("topic", "Imported"),
                    summary=conv.get("summary", ""),
                    user_message=conv.get("user_message", ""),
                    sage_response=conv.get("sage_response", ""),
                )

            logger.info(f"Imported {len(facts)} facts and {len(conversations)} conversations")
        except Exception as e:
            logger.error(f"Error importing memory: {e}")

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        """Close connections and clean up."""
        # SQLite doesn't need explicit close in most cases,
        # but WAL mode benefits from a checkpoint
        try:
            with self._lock:
                conn = self._get_conn()
                try:
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                finally:
                    conn.close()
        except Exception:
            pass
        logger.info("Memory cleanup complete")

    def wipe_everything(self) -> bool:
        """Nuke the entire database. All data lost forever."""
        try:
            self.cleanup()
            # Drop and recreate all tables
            with self._lock:
                if os.path.exists(self._db_path):
                    os.remove(self._db_path)
                self._init_db()
            logger.warning("ENTIRE DATABASE WIPED")
            return True
        except Exception as e:
            logger.error(f"Error wiping database: {e}")
            return False

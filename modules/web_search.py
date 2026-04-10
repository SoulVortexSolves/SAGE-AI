"""
SAGE 2.0 — Web Search Module (DuckDuckGo)
==========================================
Searches the web for current information.

Features:
  - DuckDuckGo search — free, no API key needed
  - Smart intent detection for search triggers
  - Weather auto-detection with user's city
  - Graceful fallback on search failure
  - Lightweight — returns only top results as text
"""

import logging
import re
from typing import List, Optional

try:
    from duckduckgo_search import DDGS
except ImportError:
    DDGS = None

logger = logging.getLogger("sage.web_search")

# ─── Constants ───────────────────────────────────────────────
MAX_RESULTS = 5           # Number of search results to return
SEARCH_TIMEOUT = 10       # Seconds before timeout
MAX_RESULT_LENGTH = 300   # Max characters per result snippet

# Keywords that suggest a web search is needed
SEARCH_TRIGGERS = [
    "latest", "current", "today", "news", "weather", "price",
    "score", "who is", "what happened", "recent", "newest",
    "trending", "live score", "stock price", "exchange rate",
    "world cup", "election", "update", "breaking news",
]


class WebSearch:
    """
    Web search using DuckDuckGo.
    
    Usage:
        search = WebSearch()
        results = search.search("latest AI news")
        text = search.search_for_answer("What is the weather in London today?")
    """

    def __init__(self, user_city: str = ""):
        """
        Initialize web search.
        
        Args:
            user_city: User's city for weather searches
        """
        self._user_city = user_city
        self._available = DDGS is not None
        logger.info(f"WebSearch initialized — available: {self._available}")

    def set_user_city(self, city: str):
        """Update the user's city for weather queries."""
        self._user_city = city

    def is_available(self) -> bool:
        """Check if search is available."""
        return self._available

    # ─── Intent Detection ────────────────────────────────────

    def needs_search(self, query: str) -> bool:
        """
        Determine if a query likely needs a web search.
        
        Args:
            query: User's input text
            
        Returns:
            bool: True if a web search would be helpful
        """
        query_lower = query.lower().strip()

        # Direct triggers
        for trigger in SEARCH_TRIGGERS:
            if trigger in query_lower:
                return True

        # Question patterns that benefit from search
        if re.search(r'(what is happening|what is going on|what is new|what\'s going on|what\'s new)', query_lower):
            return True

        # Specific entity lookups that are likely current
        if re.search(r'(who won|who is|when is|where is|how many|how much)', query_lower):
            return True

        # Not searches: jokes, greetings, simple questions, PC commands
        not_search_patterns = [
            r'tell me a joke',
            r'(hi|hello|hey|greetings)',
            r'who are you',
            r'what (can|are) you (do|do)',
            r'(good morning|good evening|good afternoon|good night)',
            r'thank',
            r'(open|close|start|stop|launch|minimize|maximize)',
            r'(screenshot|volume|mute|unmute|lock|shutdown|restart)',
            r'(what do you remember|what do you know)',
            r'(remember|forget)',
        ]
        for pattern in not_search_patterns:
            if re.search(pattern, query_lower):
                return False

        return False

    # ─── Core Search ─────────────────────────────────────────

    def search(self, query: str, max_results: int = MAX_RESULTS) -> str:
        """
        Perform a web search and return formatted results.
        
        Args:
            query: Search query string
            max_results: Number of results to return
            
        Returns:
            Formatted string with search results, or empty string on failure
        """
        if not self._available:
            logger.warning("DuckDuckGo search not available")
            return ""

        # Enhance weather queries with city
        if "weather" in query.lower() and self._user_city:
            if "in" not in query.lower() or self._user_city.lower() not in query.lower():
                query = f"weather in {self._user_city} today"

        logger.info(f"Searching: {query}")

        try:
            results_text = []

            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=max_results))

            if not results:
                logger.info("No search results found")
                return ""

            for i, r in enumerate(results[:max_results], 1):
                title = r.get("title", "")
                snippet = r.get("body", "")
                url = r.get("href", "")

                # Truncate long snippets
                if len(snippet) > MAX_RESULT_LENGTH:
                    snippet = snippet[:MAX_RESULT_LENGTH] + "..."

                if title and snippet:
                    results_text.append(f"{i}. {title}: {snippet}")
                elif snippet:
                    results_text.append(f"{i}. {snippet}")

            result_text = "\n".join(results_text)
            logger.info(f"Found {len(results_text)} results")
            return result_text

        except Exception as e:
            logger.error(f"Search error for '{query}': {e}")
            return ""

    def search_results_dict(self, query: str, max_results: int = MAX_RESULTS) -> List[dict]:
        """
        Perform search and return list of result dicts.
        Each dict has: title, snippet, url
        
        Args:
            query: Search query
            max_results: Number of results
            
        Returns:
            List of result dicts
        """
        if not self._available:
            return []

        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=max_results))

            return [
                {
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", ""),
                }
                for r in results[:max_results]
            ]
        except Exception as e:
            logger.error(f"Search error: {e}")
            return []

    def search_for_answer(self, query: str) -> Optional[str]:
        """
        Search and return a concise answer to a question.
        Tries to extract the key information.
        
        Args:
            query: The question
            
        Returns:
            Best answer string, or None
        """
        results = self.search(query, max_results=3)
        if not results:
            return None

        # Return the first result's snippet — usually the most relevant
        # The AI brain will use this as context
        return results

    def search_news(self, topic: str = "", max_results: int = 5) -> str:
        """
        Search specifically for news.
        
        Args:
            topic: News topic (empty for general news)
            max_results: Number of results
            
        Returns:
            Formatted news results
        """
        if not self._available:
            return ""

        query = f"{topic} news" if topic else "latest news today"
        return self.search(query, max_results=max_results)

    def search_weather(self, city: str = None) -> str:
        """
        Search for weather information.
        
        Args:
            city: City name (defaults to user's configured city)
            
        Returns:
            Weather information text
        """
        if not self._available:
            return ""

        target_city = city or self._user_city or "my area"
        return self.search(f"current weather in {target_city} today", max_results=3)

    def search_price(self, item: str) -> str:
        """Search for a product price."""
        if not self._available:
            return ""
        return self.search(f"{item} price", max_results=3)

    def search_score(self, query: str) -> str:
        """Search for a sports score."""
        if not self._available:
            return ""
        return self.search(f"{query} score live", max_results=3)

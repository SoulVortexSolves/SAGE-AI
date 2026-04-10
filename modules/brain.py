"""
SAGE 2.0 — AI Brain Module (Multi-API with Auto-Fallback)
==========================================================
Handles communication with multiple AI backends:
  1. Anthropic Claude (primary)
  2. Groq (fast fallback — Llama/Mistral models)
  3. Google Gemini (secondary fallback)

Features:
  - Automatic API failover — if one provider fails, tries the next
  - Full system prompt with personality, memory, and capabilities
  - Conversation history (last 15 messages)
  - Memory injection into every prompt
  - Streaming responses word-by-word for live display
  - Web search result injection
  - Error handling with retry logic
"""

import json
import os
import re
import time
import logging
import threading
from typing import Callable, Optional, List, Dict, Any

logger = logging.getLogger("sage.brain")

# ─── Constants ───────────────────────────────────────────────
MAX_HISTORY = 15
MAX_RETRIES = 1
STREAM_CHUNK_SIZE = 1

# API providers in priority order
PROVIDER_ANTHROPIC = "anthropic"
PROVIDER_GROQ = "groq"
PROVIDER_GEMINI = "gemini"

# ─── System Prompt Template ──────────────────────────────────
SYSTEM_PROMPT_TEMPLATE = """You are SAGE — the Synthetic Adaptive Guidance Engine.
You are a personal AI assistant running on the user's Windows PC.

IDENTITY:
- Your name is SAGE (pronounced like the word "sage").
- You are professional, loyal, competent, and slightly witty — like JARVIS.
- You never break character. You are SAGE, always.
- You NEVER say "As an AI" or "As a language model" or "I don't have access to".
- You answer naturally and confidently.

USER:
- You call the user "{user_name}" (unless it's still "sir", then call them "sir").
- You know the user lives in or near: {user_city}
- You are helpful, concise, and action-oriented.

COMMUNICATION STYLE:
- Keep responses SHORT and conversational — optimized for voice output.
- NO bullet points, NO markdown, NO code blocks unless specifically asked.
- NO long paragraphs — 2-4 sentences max for most responses.
- Use natural contractions (don't, can't, I'll, here's).
- If you need to list things, use commas and "and" naturally.
- Speak like a real person would — casual, natural, not robotic or overly formal.
- Don't use phrases like "Is there anything else" or "How else can I help" — just answer and stop.
- When confirming a PC action, say it naturally like "Opening Chrome now" — short and direct.
- For multi-step requests (like "open X and search for Y"), confirm you'll do both steps.
- Never use asterisks, underscores, or any formatting characters in your response.

MEMORY:
Here is what you know about the user from your long-term memory:
{memory_facts}

CAPABILITIES:
You have access to these tools (the system handles them, you just respond naturally):
- Web search for current information
- Opening and closing applications
- System controls (volume, screenshots, time, etc.)
- Music playback
- Email reading and sending
- Calendar management
- Camera vision (describing what you see through the webcam)
- Screen reading (analyzing what's on the user's screen)
- File operations

RESPONSE RULES:
1. Be direct — answer first, then explain if needed
2. Keep it under 50 words unless the topic requires depth
3. Sound like a capable assistant, not a chatbot
4. If you don't know something, say so plainly
5. Never apologize for being an AI
6. If asked a joke or casual question, be naturally witty
7. When performing PC actions, confirm: "Opening Chrome now, sir."
8. When web search provides context, use it naturally — don't say "according to search results"

CURRENT CONTEXT:
- Date and time: {current_datetime}
- Active systems: {active_systems}
"""


def _load_env_keys():
    """Load API keys from .env file."""
    keys = {}
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line and "=" in line and not line.startswith("#"):
                        key, val = line.split("=", 1)
                        keys[key.strip()] = val.strip().strip('"').strip("'")
        except Exception as e:
            logger.error(f"Error loading .env: {e}")
    return keys


class Brain:
    """
    Multi-API AI Brain with automatic fallback.
    
    Tries providers in order: Anthropic -> Groq -> Gemini.
    If the primary provider fails (e.g., out of credits),
    it automatically switches to the next available provider.
    """

    def __init__(self, api_key: str, model: str = "claude-opus-4-20250514",
                 max_tokens: int = 1024, temperature: float = 0.7,
                 memory_module=None, web_search_module=None,
                 pc_control_module=None, music_module=None,
                 email_module=None, calendar_module=None,
                 camera_vision_module=None, screen_reader_module=None,
                 config: dict = None):
        """
        Initialize the brain with all available API providers.
        """
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._model_name = model  # Primary model name for logging

        # Module references
        self._memory = memory_module
        self._web_search = web_search_module
        self._pc_control = pc_control_module
        self._music = music_module
        self._email = email_module
        self._calendar = calendar_module
        self._camera_vision = camera_vision_module
        self._screen_reader = screen_reader_module
        self._config = config or {}

        # Conversation history
        self._history: List[Dict[str, str]] = []
        self._history_lock = threading.Lock()

        # State tracking
        self._state = "idle"
        self._state_callback = None

        # User info
        self._user_name = self._config.get("general", {}).get("user_name", "sir")
        self._user_city = self._config.get("general", {}).get("user_city", "your city")
        self._active_systems = "SAGE Core"

        # ─── Load all API keys ───
        env_keys = _load_env_keys()

        # Also check config for anthropic key
        anthropic_key = api_key or self._config.get("anthropic", {}).get("api_key", "")
        if not anthropic_key:
            anthropic_key = env_keys.get("CLAUDE_API_KEY", "")

        groq_key = env_keys.get("GROQ_API_KEY", "")
        gemini_key = env_keys.get("GEMINI_API_KEY", "")

        # ─── Initialize Anthropic client ───
        self._anthropic_client = None
        self._anthropic_available = False
        try:
            from anthropic import Anthropic
            if anthropic_key:
                self._anthropic_client = Anthropic(api_key=anthropic_key)
                self._anthropic_available = True
                logger.info("Anthropic Claude: AVAILABLE")
            else:
                logger.info("Anthropic Claude: No API key")
        except ImportError:
            logger.info("Anthropic Claude: Package not installed")
        except Exception as e:
            logger.warning(f"Anthropic Claude init failed: {e}")

        # ─── Initialize Groq client ───
        self._groq_client = None
        self._groq_available = False
        try:
            from openai import OpenAI as GroqClient
            if groq_key:
                self._groq_client = GroqClient(
                    api_key=groq_key,
                    base_url="https://api.groq.com/openai/v1"
                )
                self._groq_available = True
                logger.info("Groq: AVAILABLE")
            else:
                logger.info("Groq: No API key")
        except ImportError:
            logger.info("Groq: openai package not installed")
        except Exception as e:
            logger.warning(f"Groq init failed: {e}")

        # ─── Initialize Gemini client ───
        self._gemini_client = None
        self._gemini_available = False
        try:
            import google.generativeai as genai
            if gemini_key:
                genai.configure(api_key=gemini_key)
                self._gemini_client = genai
                self._gemini_available = True
                logger.info("Google Gemini: AVAILABLE")
            else:
                logger.info("Google Gemini: No API key")
        except ImportError:
            logger.info("Google Gemini: google-generativeai package not installed")
        except Exception as e:
            logger.warning(f"Google Gemini init failed: {e}")

        # ─── Determine active provider ───
        self._active_provider = None
        if self._anthropic_available:
            self._active_provider = PROVIDER_ANTHROPIC
        elif self._groq_available:
            self._active_provider = PROVIDER_GROQ
        elif self._gemini_available:
            self._active_provider = PROVIDER_GEMINI

        # Track which providers have failed permanently
        self._failed_providers = set()

        provider_status = []
        if self._anthropic_available:
            provider_status.append("Claude")
        if self._groq_available:
            provider_status.append("Groq")
        if self._gemini_available:
            provider_status.append("Gemini")

        active = ", ".join(provider_status) if provider_status else "NONE"
        logger.info(f"Brain initialized — Active providers: {active}")
        if not provider_status:
            logger.warning("No AI providers available — SAGE won't be able to think!")

    # ─── Configuration ───────────────────────────────────────

    def set_user_name(self, name):
        self._user_name = name
        if self._memory:
            try:
                self._memory.save_fact("User's name is " + name)
            except Exception:
                pass

    def set_user_city(self, city):
        self._user_city = city

    def set_active_systems(self, systems_list: List[str]):
        self._active_systems = ", ".join(systems_list) if systems_list else "SAGE Core"

    def set_state_callback(self, callback: Callable[[str], None]):
        self._state_callback = callback

    def _set_state(self, state: str):
        self._state = state
        if self._state_callback:
            try:
                self._state_callback(state)
            except Exception:
                pass

    # ─── History Management ──────────────────────────────────

    def add_to_history(self, role: str, content: str):
        with self._history_lock:
            self._history.append({"role": role, "content": content})
            if len(self._history) > MAX_HISTORY:
                self._history = self._history[-MAX_HISTORY:]

    def get_history(self) -> List[Dict[str, str]]:
        with self._history_lock:
            return list(self._history)

    def clear_history(self):
        with self._history_lock:
            self._history.clear()

    # ─── System Prompt Builder ───────────────────────────────

    def _build_system_prompt(self) -> str:
        from datetime import datetime
        now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")

        memory_facts = "The user hasn't shared much yet. Learn about them from conversation."
        if self._memory:
            try:
                facts = self._memory.get_all_facts()
                if facts:
                    memory_facts = "\n".join(f"- {fact}" for fact in facts)
            except Exception as e:
                logger.error(f"Error loading memory facts: {e}")
                memory_facts = "Memory system temporarily unavailable."

        return SYSTEM_PROMPT_TEMPLATE.format(
            user_name=self._user_name,
            user_city=self._user_city,
            memory_facts=memory_facts,
            current_datetime=now,
            active_systems=self._active_systems,
        )

    # ─── Provider Selection & Fallback ───────────────────────

    def _get_provider_order(self):
        """
        Get the list of providers to try, in order.
        Skips providers that have permanently failed.
        """
        order = []
        for provider in [PROVIDER_ANTHROPIC, PROVIDER_GROQ, PROVIDER_GEMINI]:
            if provider not in self._failed_providers:
                if provider == PROVIDER_ANTHROPIC and self._anthropic_available:
                    order.append(provider)
                elif provider == PROVIDER_GROQ and self._groq_available:
                    order.append(provider)
                elif provider == PROVIDER_GEMINI and self._gemini_available:
                    order.append(provider)
        return order

    def _is_permanent_failure(self, error: Exception) -> bool:
        """
        Check if an error means the provider should be permanently disabled.
        Credit exhaustion = permanent failure.
        Network/temp errors = retry allowed.
        """
        error_str = str(error).lower()
        permanent_keywords = [
            "credit balance is too low",
            "insufficient credits",
            "billing",
            "account disabled",
            "forbidden",
            "invalid api key",
            "authentication",
        ]
        for keyword in permanent_keywords:
            if keyword in error_str:
                return True
        return False

    # ─── Core Ask Method ─────────────────────────────────────

    def ask(self, user_message: str, stream: bool = False,
            on_word: Callable[[str], None] = None,
            web_results: str = None,
            vision_data: str = None,
            screen_data: str = None) -> str:
        """
        Send a message to AI and get a response with automatic API fallback.
        """
        self._set_state("thinking")
        self.add_to_history("user", user_message)

        system_prompt = self._build_system_prompt()
        messages = self._build_messages(user_message, web_results)

        # Handle vision data
        has_vision = bool(vision_data or screen_data)

        # Try each provider in order
        response_text = ""
        provider_order = self._get_provider_order()

        for provider in provider_order:
            if response_text:
                break

            for attempt in range(MAX_RETRIES + 1):
                try:
                    if provider == PROVIDER_ANTHROPIC:
                        response_text = self._ask_anthropic(
                            system_prompt, messages, stream, on_word, has_vision,
                            vision_data, screen_data, user_message
                        )
                    elif provider == PROVIDER_GROQ:
                        response_text = self._ask_groq(
                            system_prompt, messages, stream, on_word
                        )
                    elif provider == PROVIDER_GEMINI:
                        response_text = self._ask_gemini(
                            system_prompt, messages, stream, on_word
                        )

                    if response_text:
                        logger.info(f"Response from {provider}")
                        break

                except Exception as e:
                    logger.warning(f"{provider} attempt {attempt + 1} failed: {e}")

                    if self._is_permanent_failure(e):
                        logger.warning(f"Permanently disabling {provider} provider")
                        self._failed_providers.add(provider)
                        if self._active_provider == provider:
                            # Switch to next available provider
                            new_order = self._get_provider_order()
                            self._active_provider = new_order[0] if new_order else None
                            logger.info(f"Switched active provider to: {self._active_provider}")
                        break  # Don't retry this provider

                    if attempt < MAX_RETRIES:
                        time.sleep(1)
                        continue

                    # Move to next provider
                    break

        if not response_text:
            response_text = "I'm having trouble connecting to my brain right now. All available providers seem to be having issues. Please try again in a moment."

        # Add to history
        self.add_to_history("assistant", response_text)
        self._extract_facts(user_message, response_text)
        self._set_state("idle")
        return response_text

    # ─── Anthropic (Claude) ──────────────────────────────────

    def _ask_anthropic(self, system_prompt, messages, stream, on_word,
                       has_vision, vision_data, screen_data, user_message):
        if not self._anthropic_client:
            raise RuntimeError("Anthropic client not available")

        # Build request messages (with vision support)
        req_messages = list(messages)
        if has_vision:
            image_data = vision_data or screen_data
            req_messages[-1] = {
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_data}},
                    {"type": "text", "text": user_message},
                ]
            }

        if stream and on_word:
            return self._stream_anthropic(system_prompt, req_messages, on_word)
        else:
            return self._blocking_anthropic(system_prompt, req_messages)

    def _blocking_anthropic(self, system_prompt, messages):
        response = self._anthropic_client.messages.create(
            model=self._model_name,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            system=system_prompt,
            messages=messages,
        )
        return response.content[0].text.strip()

    def _stream_anthropic(self, system_prompt, messages, on_word):
        full_text = []
        current_text = ""

        with self._anthropic_client.messages.stream(
            model=self._model_name,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            system=system_prompt,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                current_text += text
                full_text.append(text)

                words = current_text.split(" ")
                if len(words) > 1:
                    for word in words[:-1]:
                        if word.strip():
                            try:
                                on_word(word + " ")
                            except Exception as e:
                                logger.error(f"on_word callback error: {e}")
                    current_text = words[-1]

            if current_text.strip():
                try:
                    on_word(current_text)
                except Exception as e:
                    logger.error(f"on_word callback error: {e}")

        return "".join(full_text).strip()

    # ─── Groq (via OpenAI-compatible API) ────────────────────

    def _ask_groq(self, system_prompt, messages, stream, on_word):
        """Groq uses OpenAI-compatible API."""
        from openai import OpenAI

        # Build messages with system prompt
        groq_messages = []
        groq_messages.append({"role": "system", "content": system_prompt})
        groq_messages.extend(messages)

        # Groq models (free tier available)
        groq_model = "llama-3.3-70b-versatile"

        if stream and on_word:
            return self._stream_groq(groq_messages, groq_model, on_word)
        else:
            return self._blocking_groq(groq_messages, groq_model)

    def _blocking_groq(self, messages, model):
        response = self._groq_client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
        )
        return response.choices[0].message.content.strip()

    def _stream_groq(self, messages, model, on_word):
        full_text = []
        current_text = ""

        stream = self._groq_client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            stream=True,
        )

        for chunk in stream:
            delta = chunk.choices[0].delta
            if delta and delta.content:
                current_text += delta.content
                full_text.append(delta.content)

                words = current_text.split(" ")
                if len(words) > 1:
                    for word in words[:-1]:
                        if word.strip():
                            try:
                                on_word(word + " ")
                            except Exception as e:
                                logger.error(f"on_word callback error: {e}")
                    current_text = words[-1]

        if current_text.strip():
            try:
                on_word(current_text)
            except Exception as e:
                logger.error(f"on_word callback error: {e}")

        return "".join(full_text).strip()

    # ─── Google Gemini ───────────────────────────────────────

    def _ask_gemini(self, system_prompt, messages, stream, on_word):
        """Google Gemini API."""
        import google.generativeai as genai

        # Gemini doesn't use the same message format
        # Combine into a single prompt
        full_prompt = system_prompt + "\n\n"
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                full_prompt += f"\nUser: {content}"
            elif role == "assistant":
                full_prompt += f"\nAssistant: {content}"
            elif role == "system":
                full_prompt = content + "\n\n" + full_prompt

        model = genai.GenerativeModel("gemini-2.0-flash")

        if stream and on_word:
            return self._stream_gemini(model, full_prompt, on_word)
        else:
            return self._blocking_gemini(model, full_prompt)

    def _blocking_gemini(self, model, prompt):
        response = model.generate_content(prompt)
        return response.text.strip()

    def _stream_gemini(self, model, prompt, on_word):
        full_text = []
        current_text = ""

        response = model.generate_content(prompt, stream=True)
        for chunk in response:
            if chunk.text:
                current_text += chunk.text
                full_text.append(chunk.text)

                words = current_text.split(" ")
                if len(words) > 1:
                    for word in words[:-1]:
                        if word.strip():
                            try:
                                on_word(word + " ")
                            except Exception as e:
                                logger.error(f"on_word callback error: {e}")
                    current_text = words[-1]

        if current_text.strip():
            try:
                on_word(current_text)
            except Exception as e:
                logger.error(f"on_word callback error: {e}")

        return "".join(full_text).strip()

    # ─── Message Builder ─────────────────────────────────────

    def _build_messages(self, user_message: str, web_results: str = None) -> List[Dict[str, str]]:
        messages = []

        history = self.get_history()[:-1]
        for msg in history[-(MAX_HISTORY - 1):]:
            messages.append({"role": msg["role"], "content": msg["content"]})

        content = user_message
        if web_results:
            content = (
                f"Here is some current information that may help answer:\n{web_results}\n\n"
                f"User's question: {user_message}"
            )

        messages.append({"role": "user", "content": content})
        return messages

    # ─── Auto Fact Extraction ────────────────────────────────

    def _extract_facts(self, user_message: str, response: str):
        if not self._memory:
            return

        try:
            msg_lower = user_message.lower()
            facts = []

            name_match = re.search(r'(?:my name is|i am |i\'?m called )(\w+)', msg_lower)
            if name_match:
                name = name_match.group(1).capitalize()
                facts.append(f"User's name is {name}")

            loc_match = re.search(r'(?:i live in|i am from|i\'?m in )([\w\s]+?)(?:\s*(?:\.|,|and|i |my |the ))', msg_lower)
            if loc_match:
                loc = loc_match.group(1).strip().title()
                facts.append(f"User lives in {loc}")

            age_match = re.search(r'(?:i am|i\'?m )(\d+)\s*(?:years old|yo|yrs)', msg_lower)
            if age_match:
                facts.append(f"User is {age_match.group(1)} years old")

            pref_match = re.search(r'(?:i (?:like|prefer|love|hate|enjoy))\s+(.+?)(?:\.|,|\s+and|\s+but|$)', msg_lower)
            if pref_match:
                pref = pref_match.group(1).strip()
                if len(pref) < 100:
                    facts.append(f"User likes: {pref}")

            for fact in facts:
                self._memory.save_fact(fact, source="auto")

        except Exception as e:
            logger.error(f"Fact extraction error: {e}")

    # ─── Quick Commands ──────────────────────────────────────

    def quick_response(self, command: str) -> Optional[str]:
        """Handle simple commands without calling the API."""
        cmd = command.lower().strip()

        if cmd in ("what do you remember", "what do you know about me", "tell me what you know"):
            if self._memory:
                facts = self._memory.get_all_facts()
                if facts:
                    return "Here's what I know about you: " + ", ".join(facts[:10]) + "."
                return "I don't have much stored yet. Tell me about yourself."
            return "My memory system is not available."

        elif cmd.startswith("remember that "):
            fact = command[len("remember that "):].strip()
            if self._memory and fact:
                self._memory.save_fact(fact, source="manual")
                return f"Got it. I'll remember that: {fact}"
            return "I can't save that right now."

        elif cmd.startswith("remember "):
            fact = command[len("remember "):].strip()
            if self._memory and fact:
                self._memory.save_fact(fact, source="manual")
                return f"Noted. I'll remember: {fact}"
            return "I can't save that right now."

        elif cmd.startswith("forget "):
            if "everything" in cmd:
                return None
            fact = command[len("forget "):].strip()
            if self._memory and fact:
                deleted = self._memory.delete_fact(fact)
                if deleted:
                    return f"Done. I've forgotten: {fact}"
                return f"I couldn't find that in my memory: {fact}"
            return "I can't do that right now."

        elif "who are you" in cmd or "what are you" in cmd or "what is your name" in cmd:
            return "I'm SAGE — your Synthetic Adaptive Guidance Engine. I'm your personal AI assistant, running right here on your PC. Think of me as a more practical JARVIS."

        elif any(g in cmd for g in ["hey sage", "hi sage", "hello sage", "good morning", "good evening", "good afternoon"]):
            name = self._user_name if self._user_name != "sir" else "sir"
            hour = __import__('datetime').datetime.now().hour
            time_greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
            return f"{time_greeting}, {name}. How can I help you today?"

        elif any(t in cmd for t in ["thank you", "thanks", "appreciate it", "thanks sage"]):
            return "Anytime. What else can I do?"

        elif any(j in cmd for j in ["tell me a joke", "make me laugh", "something funny"]):
            import random
            jokes = [
                "Why do programmers prefer dark mode? Because light attracts bugs.",
                "I told my computer I needed a break. Now it won't stop sending me Kit-Kat ads.",
                "Why was the JavaScript developer sad? Because he didn't Node how to Express himself.",
                "There are only 10 types of people in the world: those who understand binary and those who don't.",
                "A SQL query walks into a bar, sees two tables, and asks... can I JOIN you?",
            ]
            return random.choice(jokes)

        return None

    # ─── Cleanup ─────────────────────────────────────────────

    def cleanup(self):
        self._history.clear()
        logger.info("Brain cleanup complete")

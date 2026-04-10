================================================================================
  SAGE 2.0 — Synthetic Adaptive Guidance Engine
  Production-Ready Personal AI Assistant
================================================================================

QUICK START
-----------
1. Double-click setup.py (or run: python setup.py)
2. Enter your Anthropic API key when prompted
3. Enter your name and city
4. Wait for dependencies to install (5-15 minutes)
5. SAGE launches automatically

After setup, to run SAGE manually:
   cd "C:\Users\soulv\Desktop\SAGE 2.0"
   venv\Scripts\activate
   python sage.py


REQUIREMENTS
------------
- Windows 10/11
- Python 3.10 or higher
- 4-8GB RAM minimum (SAGE is optimized for low RAM)
- Microphone (for voice input)
- Speakers/headphones (for voice output)
- Webcam (optional — for face recognition and camera vision)
- Internet connection (for Claude API and web search)
- Anthropic API key (get at: https://console.anthropic.com/settings/keys)


FOLDER STRUCTURE
----------------
SAGE 2.0/
├── sage.py                    ← Main entry point (run this)
├── setup.py                   ← One-click setup installer
├── requirements.txt           ← All Python dependencies
├── README.txt                 ← This file
│
├── config/
│   ├── config.json            ← All settings and API keys
│   ├── credentials.json       ← Google OAuth credentials (for Gmail/Calendar)
│   └── token_gmail.pickle     ← Auto-generated Gmail auth token
│
├── modules/
│   ├── voice_input.py         ← Microphone + faster-whisper STT
│   ├── voice_output.py        ← edge-tts + pygame TTS
│   ├── brain.py               ← Claude API brain
│   ├── memory.py              ← SQLite3 long-term memory
│   ├── web_search.py          ← DuckDuckGo search
│   ├── pc_control.py          ← App/system/file/browser control
│   ├── music.py               ← YouTube music player
│   ├── email_control.py       ← Gmail management
│   ├── calendar_control.py    ← Google Calendar management
│   ├── face_recognition.py    ← Face login system
│   ├── camera_vision.py       ← Webcam vision for Claude
│   ├── screen_reader.py       ← Screen capture for Claude
│   └── ui.py                  ← Full futuristic UI
│
├── memory/
│   ├── sage_memory.db         ← SQLite3 memory database
│   └── playlists.json         ← Music playlists
│
├── logs/
│   └── sage_errors.log        ← Error log for debugging
│
├── assets/
│   ├── faces/                 ← Stored face encodings
│   │   └── known_faces.json
│   ├── audio/                 ← Temporary TTS audio files
│   └── models/                ← Whisper model files
│
└── venv/                      ← Virtual environment (auto-created by setup.py)


CONFIGURATION
-------------
Edit config/config.json to change settings:

{
  "anthropic": {
    "api_key": "YOUR_API_KEY_HERE",      ← Required for SAGE to think
    "model": "claude-opus-4-20250514"    ← Model to use
  },
  "voice": {
    "tts_voice": "en-US-GuyNeural",      ← TTS voice (see edge-tts docs for others)
    "stt_model_size": "base",             ← Whisper model: tiny, base, small, medium, large-v3
    "speech_rate": 1.0,                   ← Speed multiplier
    "volume": 1.0                         ← Volume multiplier
  },
  "wake_word": {
    "enabled": false,                     ← Enable "Hey SAGE" wake word
    "phrase": "hey sage"
  },
  "face_recognition": {
    "enabled": true,                      ← Enable face recognition login
    "tolerance": 0.6,                     ← Lower = stricter matching
    "user_name": ""
  },
  "email": {
    "enabled": false,                     ← Enable Gmail integration
    "credentials_file": "credentials.json",
    "token_file": "token.pickle"
  },
  "calendar": {
    "enabled": false,                     ← Enable Google Calendar
    "check_interval_minutes": 30,         ← How often to check for events
    "credentials_file": "credentials.json",
    "token_file": "token.pickle"
  },
  "ui": {
    "theme_color": "#00FFFF",             ← Primary glow color
    "window_width": 1200,
    "window_height": 750
  },
  "general": {
    "user_name": "sir",                   ← What SAGE calls you
    "user_city": "",                      ← Your city (for weather)
    "log_errors": true,
    "auto_restart_on_crash": true         ← Auto-restart if SAGE crashes
  }
}


VOICE COMMANDS
--------------
Just speak naturally. SAGE understands:

GENERAL:
  "Hey SAGE" (if wake word enabled)
  "What's the weather?"
  "Tell me a joke"
  "What do you remember?"
  "Remember that I like pizza"
  "Forget that I like pizza"

MUSIC:
  "Play lofi hip hop"
  "Pause music"
  "Next song"
  "What's playing?"

EMAIL:
  "Check my emails"
  "Read my latest email"
  "Send an email to John"

CALENDAR:
  "What's my schedule today?"
  "Am I free at 3pm?"
  "Add a dentist appointment tomorrow at 2pm"

PC CONTROL:
  "Open Chrome"
  "Close Spotify"
  "Take a screenshot"
  "Volume up / Volume down / Mute"
  "What time is it?"
  "Open my downloads folder"
  "Minimize all windows"

VISION:
  "What do you see?" (uses webcam)
  "Who is this?" (uses webcam)
  "What's on my screen?" (reads screen)
  "Read my screen" (OCR on screenshot)


SETTING UP GMAIL & CALENDAR
----------------------------
1. Go to https://console.cloud.google.com/
2. Create a new project (or use existing one)
3. Enable the Gmail API and Google Calendar API
4. Go to "Credentials" → "Create Credentials" → "OAuth client ID"
5. Choose "Desktop app" as the application type
6. Download the JSON file
7. Save it as config/credentials.json (replace the template)
8. Run the OAuth setup script (will be provided in a future update)
9. Or manually run Python and authenticate:
   
   from google_auth_oauthlib.flow import InstalledAppFlow
   flow = InstalledAppFlow.from_client_secrets_file(
       "config/credentials.json",
       scopes=["https://www.googleapis.com/auth/gmail.readonly",
               "https://www.googleapis.com/auth/gmail.send",
               "https://www.googleapis.com/auth/calendar"]
   )
   creds = flow.run_local_server(port=0)
   
10. The token will be saved automatically for future use


TROUBLESHOOTING
---------------
Q: SAGE crashes on startup
A: Check logs/sage_errors.log for the error. Common issues:
   - Missing API key → set it in config/config.json
   - Missing dependencies → run: venv\Scripts\pip install -r requirements.txt
   - face-recognition needs CMake + Visual C++ Build Tools on Windows

Q: Microphone doesn't work
A: Make sure your default input device is set correctly in Windows.
   SAGE auto-detects the best available microphone.

Q: Voice output doesn't work
A: edge-tts requires internet. Check your connection.
   Also check your speakers are working and not muted.

Q: "anthropic" or "duckduckgo-search" not found
A: Run: venv\Scripts\activate
   Then: pip install anthropic duckduckgo-search

Q: face-recognition won't install
A: You need CMake and Visual C++ Build Tools:
   1. Install CMake: https://cmake.org/download/
   2. Install Build Tools: https://visualstudio.microsoft.com/visual-cpp-build-tools/
   3. Re-run: pip install face-recognition

Q: Music doesn't play
A: Check that yt-dlp and youtubesearchpython are installed:
   pip install yt-dlp youtubesearchpython

Q: SAGE is too slow
A: Try using a smaller Whisper model. Change "stt_model_size" to "tiny"
   in config/config.json.


USEFUL EDGE-TTS VOICES
----------------------
Change "tts_voice" in config.json to any of these:
  en-US-GuyNeural        — Natural male (default)
  en-US-JennyNeural      — Natural female
  en-US-DavisNeural      — Deep male
  en-GB-SoniaNeural       — British female
  en-GB-RyanNeural       — British male
  en-AU-NatashaNeural    — Australian female


ADVANCED — COMMAND LINE USAGE
------------------------------
You can also run SAGE modules individually for testing:

  python -c "from modules.voice_input import VoiceInput; vi = VoiceInput(); vi.start_listening(); print(vi.get_transcription())"
  python -c "from modules.voice_output import VoiceOutput; vo = VoiceOutput(); vo.speak('Hello world'); vo.wait_until_done()"
  python -c "from modules.memory import Memory; m = Memory(); m.save_fact('test'); print(m.get_all_facts())"
  python -c "from modules.web_search import WebSearch; s = WebSearch(); print(s.search('Python programming'))"


SUPPORT & UPDATES
-----------------
For issues, check logs/sage_errors.log first.
The error log contains the full stack trace for any crashes.

This is a standalone system — no cloud dependency beyond the Claude API.
All voice processing, memory, and PC control happen locally on your machine.


================================================================================
  "I'm SAGE — your personal AI assistant. How can I help, sir?"
================================================================================

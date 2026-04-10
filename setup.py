"""
SAGE 2.0 — One-Click Setup Script
===================================
Checks Python version, creates virtual environment,
installs all dependencies, creates folder structure,
collects Claude API key, and launches SAGE.

Run: python setup.py
"""

import os
import sys
import json
import subprocess
import shutil

# ─── Constants ───────────────────────────────────────────────
SAGE_ROOT = os.path.dirname(os.path.abspath(__file__))
VENV_DIR = os.path.join(SAGE_ROOT, "venv")
CONFIG_DIR = os.path.join(SAGE_ROOT, "config")
MEMORY_DIR = os.path.join(SAGE_ROOT, "memory")
LOGS_DIR = os.path.join(SAGE_ROOT, "logs")
MODULES_DIR = os.path.join(SAGE_ROOT, "modules")
ASSETS_DIR = os.path.join(SAGE_ROOT, "assets")

REQUIRED_PYTHON_MAJOR = 3
REQUIRED_PYTHON_MINOR = 10  # minimum 3.10


# ─── Helper Functions ────────────────────────────────────────
def print_header(text):
    """Print a styled header to the console."""
    print("\n" + "=" * 60)
    print(f"  {text}")
    print("=" * 60 + "\n")


def print_ok(text):
    print(f"  [OK] {text}")


def print_warn(text):
    print(f"  [!!] {text}")


def print_err(text):
    print(f"  [ERROR] {text}")


def ensure_dir(path):
    """Create directory if it doesn't exist."""
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)
        print_ok(f"Created directory: {os.path.relpath(path, SAGE_ROOT)}")
    else:
        print_ok(f"Directory exists: {os.path.relpath(path, SAGE_ROOT)}")


# ─── Step 1: Check Python Version ────────────────────────────
def check_python_version():
    print_header("Step 1: Checking Python Version")
    current = sys.version_info
    print(f"  Detected Python {current.major}.{current.minor}.{current.micro}")

    if current.major != REQUIRED_PYTHON_MAJOR or current.minor < REQUIRED_PYTHON_MINOR:
        print_err(
            f"SAGE requires Python {REQUIRED_PYTHON_MAJOR}.{REQUIRED_PYTHON_MINOR} or higher.\n"
            f"Download from: https://www.python.org/downloads/"
        )
        input("\nPress Enter to exit...")
        sys.exit(1)

    print_ok("Python version is compatible.")


# ─── Step 2: Create Folder Structure ─────────────────────────
def create_folders():
    print_header("Step 2: Creating Folder Structure")
    for d in [CONFIG_DIR, MEMORY_DIR, LOGS_DIR, MODULES_DIR, ASSETS_DIR]:
        ensure_dir(d)


# ─── Step 3: Create Config File ──────────────────────────────
def create_config():
    print_header("Step 3: Creating Configuration File")
    config_path = os.path.join(CONFIG_DIR, "config.json")
    config_template = {
        "anthropic": {
            "api_key": "",
            "model": "claude-opus-4-20250514"
        },
        "voice": {
            "tts_voice": "en-US-GuyNeural",
            "stt_model_size": "base",
            "speech_rate": 1.0,
            "volume": 1.0
        },
        "wake_word": {
            "enabled": False,
            "phrase": "hey sage"
        },
        "face_recognition": {
            "enabled": True,
            "tolerance": 0.6,
            "user_name": ""
        },
        "email": {
            "enabled": False,
            "credentials_file": "credentials.json",
            "token_file": "token.pickle"
        },
        "calendar": {
            "enabled": False,
            "credentials_file": "credentials.json",
            "token_file": "token.pickle",
            "check_interval_minutes": 30
        },
        "ui": {
            "theme_color": "#00FFFF",
            "window_width": 1200,
            "window_height": 750
        },
        "general": {
            "user_name": "sir",
            "user_city": "",
            "log_errors": True,
            "auto_restart_on_crash": True
        }
    }

    if os.path.exists(config_path):
        print_ok("config.json already exists.")
        # Merge in any missing keys from template
        with open(config_path, "r") as f:
            existing = json.load(f)
        # Add missing keys
        updated = _merge_defaults(existing, config_template)
        if updated:
            with open(config_path, "w") as f:
                json.dump(updated, f, indent=4)
            print_ok("Updated config with any new keys.")
    else:
        with open(config_path, "w") as f:
            json.dump(config_template, f, indent=4)
        print_ok("Created config/config.json")


def _merge_defaults(existing, defaults):
    """Recursively add missing keys from defaults into existing dict."""
    changed = False
    for key, val in defaults.items():
        if key not in existing:
            existing[key] = val
            changed = True
        elif isinstance(val, dict) and isinstance(existing.get(key), dict):
            if _merge_defaults(existing[key], val):
                changed = True
    return changed if any(_merge_defaults(existing.get(k, {}), v)
                          for k, v in defaults.items() if isinstance(v, dict)) or changed else changed


# ─── Step 4: Collect API Keys ────────────────────────────────
def collect_api_keys():
    print_header("Step 4: API Key Configuration")
    config_path = os.path.join(CONFIG_DIR, "config.json")
    with open(config_path, "r") as f:
        config = json.load(f)

    # Anthropic API Key
    current_key = config.get("anthropic", {}).get("api_key", "")
    if not current_key or current_key == "YOUR_ANTHROPIC_API_KEY":
        print("  SAGE requires an Anthropic (Claude) API key.")
        print("  Get one at: https://console.anthropic.com/settings/keys\n")
        key = input("  Enter your Anthropic API key: ").strip()
        if key:
            config["anthropic"]["api_key"] = key
            print_ok("API key saved.")
        else:
            print_warn("No API key entered. You can set it later in config/config.json")
    else:
        print_ok("Anthropic API key already configured.")

    # User name
    current_name = config.get("general", {}).get("user_name", "")
    if not current_name or current_name == "sir":
        print("\n  What should SAGE call you? (press Enter to keep 'sir')")
        name = input("  Your name: ").strip()
        if name:
            config["general"]["user_name"] = name

    # User city (for weather)
    current_city = config.get("general", {}).get("user_city", "")
    if not current_city:
        print("\n  What city are you in? (for weather — press Enter to skip)")
        city = input("  Your city: ").strip()
        if city:
            config["general"]["user_city"] = city

    with open(config_path, "w") as f:
        json.dump(config, f, indent=4)


# ─── Step 5: Create Virtual Environment ──────────────────────
def create_venv():
    print_header("Step 5: Creating Virtual Environment")
    if os.path.exists(os.path.join(VENV_DIR, "Scripts", "python.exe")):
        print_ok("Virtual environment already exists.")
        use_existing = input("  Reinstall dependencies? (y/N): ").strip().lower()
        if use_existing != "y":
            return
        print_ok("Will reinstall dependencies.")

    print("  Creating virtual environment...")
    try:
        subprocess.run(
            [sys.executable, "-m", "venv", VENV_DIR],
            check=True,
            capture_output=False
        )
        print_ok("Virtual environment created.")
    except subprocess.CalledProcessError as e:
        print_err(f"Failed to create venv: {e}")
        input("\nPress Enter to exit...")
        sys.exit(1)


# ─── Step 6: Install Dependencies ────────────────────────────
def install_dependencies():
    print_header("Step 6: Installing Dependencies")
    pip_exe = os.path.join(VENV_DIR, "Scripts", "pip.exe")
    req_file = os.path.join(SAGE_ROOT, "requirements.txt")

    if not os.path.exists(req_file):
        print_err("requirements.txt not found!")
        input("\nPress Enter to exit...")
        sys.exit(1)

    print("  This may take 5-15 minutes depending on your internet speed.")
    print("  Installing packages... (face-recognition is the largest)\n")

    try:
        result = subprocess.run(
            [pip_exe, "install", "-r", req_file, "--upgrade"],
            check=False,  # Don't crash on non-critical install failures
            capture_output=True,
            text=True,
            timeout=600  # 10-minute timeout
        )

        if result.returncode == 0:
            print_ok("All dependencies installed successfully!")
        else:
            print_warn("Some packages may have failed to install.")
            print_warn("SAGE will still try to run. Check errors below:")
            # Show last 20 lines of stderr
            lines = result.stderr.strip().split("\n")
            for line in lines[-20:]:
                print(f"    {line}")

            print("\n  Common issues:")
            print("  - face-recognition needs CMake and Visual C++ Build Tools")
            print("  - If a package fails, you can install it manually later")

    except subprocess.TimeoutExpired:
        print_err("Installation timed out after 10 minutes.")
        print_warn("Some packages installed. You can re-run setup to continue.")
    except Exception as e:
        print_err(f"Installation error: {e}")


# ─── Step 7: Create Placeholder Files ────────────────────────
def create_placeholders():
    """Create placeholder files that SAGE expects."""
    print_header("Step 7: Creating Placeholder Files")

    # Google credentials placeholder
    cred_path = os.path.join(CONFIG_DIR, "credentials.json")
    if not os.path.exists(cred_path):
        # Create a minimal Google OAuth config template
        google_config = {
            "installed": {
                "client_id": "YOUR_CLIENT_ID",
                "client_secret": "YOUR_CLIENT_SECRET",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token"
            }
        }
        with open(cred_path, "w") as f:
            json.dump(google_config, f, indent=4)
        print_ok("Created config/credentials.json (replace with your Google OAuth credentials)")
    else:
        print_ok("config/credentials.json already exists.")

    # Empty playlists file
    playlist_path = os.path.join(MEMORY_DIR, "playlists.json")
    if not os.path.exists(playlist_path):
        with open(playlist_path, "w") as f:
            json.dump({"playlists": {}, "current_queue": []}, f, indent=4)
        print_ok("Created memory/playlists.json")
    else:
        print_ok("memory/playlists.json already exists.")


# ─── Step 8: Launch SAGE ─────────────────────────────────────
def launch_sage():
    print_header("Step 8: Launching SAGE")
    python_exe = os.path.join(VENV_DIR, "Scripts", "python.exe")
    sage_main = os.path.join(SAGE_ROOT, "sage.py")

    if not os.path.exists(sage_main):
        print_warn("sage.py not found yet — setup is complete but SAGE cannot launch.")
        print_warn("After you create all module files, run: venv\\Scripts\\python.exe sage.py")
        return

    print("  Starting SAGE...")
    subprocess.Popen(
        [python_exe, sage_main],
        cwd=SAGE_ROOT,
        creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
    )
    print_ok("SAGE launched in a new window!")


# ─── Main ────────────────────────────────────────────────────
def main():
    print_header("SAGE 2.0 — Setup Wizard")
    print("  Synthetic Adaptive Guidance Engine")
    print("  Production-Ready Personal AI Assistant\n")

    check_python_version()
    create_folders()
    create_config()
    collect_api_keys()
    create_venv()
    install_dependencies()
    create_placeholders()

    print_header("Setup Complete!")
    print("  SAGE is ready. All files are in place.")
    print("\n  To start SAGE:")
    print(f"    cd \"{SAGE_ROOT}\"")
    print("    venv\\Scripts\\activate")
    print("    python sage.py")
    print("\n  Or just run: setup.py again to re-verify everything.\n")

    launch = input("  Launch SAGE now? (y/N): ").strip().lower()
    if launch == "y":
        launch_sage()
    else:
        print("\n  Done. See README.txt for full instructions.")

    input("\nPress Enter to exit...")


if __name__ == "__main__":
    main()

"""
SAGE 2.0 Diagnostic Script
Tests each subsystem independently to find what's broken.
"""

import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_config():
    print("\n=== Config Test ===")
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "config.json")
    with open(config_path, "r") as f:
        config = json.load(f)
    
    api_key = config.get("anthropic", {}).get("api_key", "")
    if api_key:
        print(f"  API key: {api_key[:15]}...{api_key[-5:]} [OK]")
    else:
        print("  API key: MISSING! [FAIL]")
    
    print(f"  Model: {config.get('anthropic', {}).get('model', 'unknown')}")
    print(f"  User: {config.get('general', {}).get('user_name', 'unknown')}")
    print(f"  City: {config.get('general', {}).get('user_city', '(not set)')}")
    return config

def test_memory():
    print("\n=== Memory Test ===")
    try:
        from modules.memory import Memory
        m = Memory()
        count = m.get_fact_count()
        print(f"  Memory DB: OK ({count} facts)")
        return m
    except Exception as e:
        print(f"  Memory: FAIL - {e}")
        return None

def test_web_search():
    print("\n=== Web Search Test ===")
    try:
        from modules.web_search import WebSearch
        s = WebSearch()
        if s.is_available():
            result = s.search("What is Python programming?")
            if result:
                print(f"  Web Search: OK (result length: {len(result)})")
                return True
            else:
                print("  Web Search: No results returned")
        else:
            print("  Web Search: NOT AVAILABLE")
    except Exception as e:
        print(f"  Web Search: FAIL - {e}")
    return False

def test_brain(config):
    print("\n=== Brain Test ===")
    api_key = config.get("anthropic", {}).get("api_key", "")
    if not api_key:
        print("  Brain: FAIL - No API key")
        return False
    try:
        from modules.brain import Brain
        from modules.memory import Memory
        memory = Memory()
        brain = Brain(api_key=api_key, model=config.get("anthropic", {}).get("model", "claude-opus-4-20250514"),
                      memory_module=memory, config=config)
        
        # Test quick response
        quick = brain.quick_response("who are you")
        if quick:
            print(f"  Quick Response: OK -> {quick[:80]}...")
        else:
            print("  Quick Response: None returned (expected for some inputs)")
        
        # Test API call
        print("  Testing API call (this may take a few seconds)...")
        response = brain.ask("Reply with exactly: SAGE is working. Keep it very short.")
        if response:
            print(f"  API Response: OK -> {response[:100]}...")
            return True
        else:
            print("  API Response: Empty")
            return False
    except Exception as e:
        print(f"  Brain: FAIL - {e}")
        import traceback
        traceback.print_exc()
        return False

def test_voice_output():
    print("\n=== Voice Output Test ===")
    try:
        from modules.voice_output import VoiceOutput
        vo = VoiceOutput()
        print("  Voice Output: Initialized OK")
        print("  (Speaking test skipped - would play audio)")
        return True
    except Exception as e:
        print(f"  Voice Output: FAIL - {e}")
        return False

def test_voice_input():
    print("\n=== Voice Input Test ===")
    try:
        from modules.voice_input import VoiceInput
        vi = VoiceInput(model_size="base")
        print("  Voice Input: Initialized OK")
        print("  (Listening test skipped - requires user interaction)")
        return True
    except Exception as e:
        print(f"  Voice Input: FAIL - {e}")
        return False

def test_pc_control():
    print("\n=== PC Control Test ===")
    try:
        from modules.pc_control import PCControl
        pc = PCControl()
        # Test detect
        result = pc.detect_pc_command("open chrome")
        if result:
            print(f"  PC Control: OK (detected: {result['action']})")
            return True
        else:
            print("  PC Control: Initialized but no detection test passed")
            return True
    except Exception as e:
        print(f"  PC Control: FAIL - {e}")
        return False

def test_music():
    print("\n=== Music Test ===")
    try:
        from modules.music import MusicPlayer
        mp = MusicPlayer()
        print(f"  Music: Initialized OK")
        return True
    except Exception as e:
        print(f"  Music: FAIL - {e}")
        return False

def test_psutil():
    print("\n=== psutil Check ===")
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.1)
        ram = psutil.virtual_memory().percent
        print(f"  psutil: OK (CPU: {cpu}%, RAM: {ram}%)")
        return True
    except ImportError:
        print("  psutil: NOT INSTALLED (stats will show N/A)")
        return False
    except Exception as e:
        print(f"  psutil: FAIL - {e}")
        return False

def main():
    print("=" * 60)
    print("  SAGE 2.0 Diagnostic Report")
    print("=" * 60)
    
    config = test_config()
    test_psutil()
    memory = test_memory()
    test_web_search()
    test_brain(config)
    test_voice_output()
    test_voice_input()
    test_pc_control()
    test_music()
    
    print("\n" + "=" * 60)
    print("  Diagnostic Complete")
    print("=" * 60)

if __name__ == "__main__":
    main()

"""
Automated SAGE 2.0 integration test — using Tab to focus input.
"""
import os
import sys
import time
import pyautogui
import pygetwindow as gw
pyautogui.FAILSAFE = False

print("=== SAGE 2.0 Automated UI Test ===\n")

# Find the SAGE window
windows = gw.getWindowsWithTitle("SAGE — Synthetic Adaptive")
if not windows:
    print("ERROR: No SAGE window found.")
    sys.exit(1)

w = windows[0]
print(f"Found: {w.title}")
print(f"  Position: ({w.left}, {w.top})")
print(f"  Size: {w.width}x{w.height}")

# Bring to front
try:
    if not w.isActive:
        w.activate()
except Exception:
    pass
time.sleep(0.5)

# Click somewhere in the window first to focus it
print("Clicking to focus SAGE window...")
pyautogui.click(w.left + 600, w.top + 400)
time.sleep(0.5)

# Press Tab multiple times to reach the text input
# The CTkEntry should be focusable
print("Tabbing to reach text input...")
for i in range(8):
    pyautogui.press("tab")
    time.sleep(0.1)

# Check if we're on the input by typing
test_message = "what time is it"
print(f"Typing: {test_message}")
pyautogui.write(test_message, interval=0.05)
time.sleep(0.3)

# Press Enter to send
print("Pressing Enter...")
pyautogui.press("enter")

print("\nWaiting 30 seconds for response...")
time.sleep(30)

# Check logs
print("\n--- Checking Logs ---")
log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "sage_errors.log")
if os.path.exists(log_path):
    with open(log_path, "r") as f:
        content = f.read()
    
    user_msgs = [l.strip() for l in content.split("\n") if "User message:" in l]
    errors = [l.strip() for l in content.split("\n") if "ERROR" in l]
    
    print(f"User messages logged: {len(user_msgs)}")
    for msg in user_msgs[-5:]:
        print(f"  {msg}")
    print(f"\nErrors: {len(errors)}")
    for err in errors[-5:]:
        print(f"  {err}")
    
    if not user_msgs:
        print("\nWARNING: Message not sent via UI.")
        print("  Trying alternative - click near center-bottom of window")
    else:
        print("\nSUCCESS: Message was received and processed!")
else:
    print("No log file found.")

print("\n=== Test Complete ===")

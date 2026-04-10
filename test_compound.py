import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.pc_control import PCControl

pc = PCControl()

# Test 1: Simple command
print("=== Test 1: Simple command ===")
cmd = pc.detect_pc_command("open chrome")
print(f"Detected: {cmd}")
print(f"Compound: {cmd.get('compound_commands', 'None')}")

# Test 2: Compound command
print("\n=== Test 2: Compound command ===")
cmd2 = pc.detect_pc_command("open chrome and search for dog")
print(f"Detected: {cmd2}")
compound = cmd2.get('compound_commands', [])
print(f"Compound commands: {len(compound)}")
for i, c in enumerate(compound):
    print(f"  Step {i+1}: {c['action']} -> {c['description']}")

# Test 3: Another compound
print("\n=== Test 3: Search on Google ===")
cmd3 = pc.detect_pc_command("search for latest AI news on google")
print(f"Detected: {cmd3}")

# Test 4: YouTube search
print("\n=== Test 4: Search on YouTube ===")
cmd4 = pc.detect_pc_command("search for python tutorial on youtube")
print(f"Detected: {cmd4}")

print("\n=== All tests complete ===")

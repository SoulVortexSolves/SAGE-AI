"""Quick test for the new multi-API brain."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=== Brain Multi-API Test ===\n")

# Initialize brain
from modules.brain import Brain

brain = Brain(
    api_key="",  # Empty to test .env loading
    model="claude-opus-4-20250514",
    config={"general": {"user_name": "sir", "user_city": ""}}
)

print(f"\nProvider order: {brain._get_provider_order()}")
print(f"Active provider: {brain._active_provider}")
print(f"Anthropic available: {brain._anthropic_available}")
print(f"Groq available: {brain._groq_available}")
print(f"Gemini available: {brain._gemini_available}")

# Test quick response
quick = brain.quick_response("who are you")
print(f"\nQuick response: {quick}")

# Test full API call
print("\n--- Testing API call ---")
response = brain.ask("Reply with exactly: Hello from SAGE. Testing is successful.")
print(f"Response: {response}")
print(f"\nActive provider used: {brain._active_provider}")

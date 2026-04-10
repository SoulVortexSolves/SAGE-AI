import asyncio, edge_tts, os, time, sys

voices_to_test = [
    "en-US-AndrewNeural",
    "en-US-BrianNeural", 
    "en-US-ChristopherNeural",
    "en-US-GuyNeural",
    "en-US-EricNeural",
    "en-US-JennyNeural",
]

test_text = "Hello sir, I'm SAGE, your personal AI assistant. How can I help you today?"

async def test_voice(voice_name):
    try:
        output_file = f"voice_test_{voice_name.replace('-Neural','')}.mp3"
        communicate = edge_tts.Communicate(text=test_text, voice=voice_name)
        await communicate.save(output_file)
        size = os.path.getsize(output_file)
        print(f"  {voice_name}: {size} bytes - {output_file}")
        return True
    except Exception as e:
        print(f"  {voice_name}: FAILED - {e}")
        return False

async def main():
    print(f"Testing {len(voices_to_test)} voices...\n")
    for v in voices_to_test:
        await test_voice(v)
    print("\nAll samples generated! Play them to compare:")
    for v in voices_to_test:
        name = v.replace('en-US-', '').replace('Neural', '')
        print(f"  voice_test_{name}.mp3")

asyncio.run(main())

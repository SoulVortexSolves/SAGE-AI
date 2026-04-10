import asyncio, edge_tts

async def main():
    voices = await edge_tts.list_voices()
    english_voices = [v for v in voices if v['Locale'].startswith('en-US')]
    print(f'Found {len(english_voices)} US English voices:')
    for v in english_voices:
        print(f"  {v['ShortName']} ({v.get('Gender', '?')})")

asyncio.run(main())

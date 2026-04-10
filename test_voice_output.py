import sys, time, logging
logging.basicConfig(level=logging.INFO, format='%(name)s %(levelname)s %(message)s', 
                    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler("test_vo_out.log")])

print("Testing VoiceOutput module...", flush=True)
from modules.voice_output import VoiceOutput

vo = VoiceOutput()
print(f"SAPI5: {vo._sapi_available}", flush=True)
print(f"edge-tts: {vo._edge_tts_available}", flush=True)

print("Queueing speech...", flush=True)
vo.speak("Hello sir, this is SAGE speaking using Windows text-to-speech.")

print("Waiting 5 seconds...", flush=True)
time.sleep(5)
print("Done waiting.", flush=True)

vo.cleanup()
print("Cleanup done.", flush=True)

with open("test_vo_out.log", "r") as f:
    print("LOG OUTPUT:", flush=True)
    print(f.read(), flush=True)

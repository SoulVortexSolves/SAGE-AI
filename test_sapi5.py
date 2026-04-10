import sys, time

out = []
def log(msg):
    out.append(msg)
    with open("test_voice_out.txt", "w") as f:
        f.write("\n".join(out))

try:
    import win32com.client
    log("SAPI5: Importing win32com.client... OK")
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    log("Dispatch: OK")
    voices = voice.GetVoices()
    log(f"Voices available: {voices.Count}")
    for i in range(min(5, voices.Count)):
        v = voices.Item(i)
        log(f"  Voice {i}: {v.GetDescription()}")
    
    if voices.Count > 0:
        voice.Voice = voices.Item(0)
        voice.Rate = 0
        voice.Volume = 100
        log("Voice configured")
        log("Speaking: Hello from SAPI5 text-to-speech test")
        
        voice.Speak("Hello from SAPI5 text-to-speech test", 1)
        log("Speak called async, waiting 3 seconds...")
        time.sleep(3)
        
        # Check if still speaking
        result = voice.WaitUntilDone(0)
        log(f"WaitUntilDone result: {result}")
        
    log("SUCCESS: SAPI5 test complete")
except ImportError:
    log("FAIL: win32com not installed")
except Exception as e:
    log(f"FAIL: {e}")
    import traceback
    log(traceback.format_exc())

log("DONE")

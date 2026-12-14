"""Voice output: the offline voice already installed in Windows."""
import threading


class Mouth:
    def __init__(self):
        self.lock = threading.Lock()
        self.engine = None
        try:
            import pyttsx3
            self.engine = pyttsx3.init()
        except Exception:
            self.engine = None

    def speak(self, text):
        if not text:
            return
        print("AI:", text)
        if self.engine:
            with self.lock:
                try:
                    self.engine.say(text)
                    self.engine.runAndWait()
                except Exception:
                    pass
        else:
            print("(install a TTS voice: pip install pyttsx3)")

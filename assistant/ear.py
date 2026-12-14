"""Voice input: same Vosk engine as the phone, same models."""
import json
import os
import queue

from .brain import DATA_DIR

MODELS_DIR = os.path.join(DATA_DIR, "models")
MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
MODEL_NAME = "vosk-model-small-en-us-0.15"
SAMPLE_RATE = 16000


def model_path():
    return os.path.join(MODELS_DIR, MODEL_NAME)


def ensure_model(progress=lambda s: None):
    path = model_path()
    if os.path.isdir(path):
        return path
    os.makedirs(MODELS_DIR, exist_ok=True)
    import zipfile
    r = __import__("requests")
    progress("Downloading the voice model (~40 MB, one time only)...")
    tmp = path + ".zip"
    with r.get(MODEL_URL, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                f.write(chunk)
    progress("Unpacking...")
    with zipfile.ZipFile(tmp) as z:
        z.extractall(MODELS_DIR)
    os.remove(tmp)
    progress("Voice model ready.")
    return path


class Ear:
    def __init__(self, progress=lambda s: None):
        from vosk import Model, KaldiRecognizer
        path = ensure_model(progress)
        self.model = Model(path)
        self.rec = KaldiRecognizer(self.model, SAMPLE_RATE)
        import sounddevice as sd
        self.sd = sd

    def listen_once(self, seconds=6.0):
        """Record from the default mic for a few seconds, return the transcript."""
        q = queue.Queue()

        def callback(indata, frames, time_info, status):
            q.put(bytes(indata))

        with self.sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=8000,
                                    dtype="int16", channels=1, callback=callback):
            import time as _time
            got = []
            end = _time.time() + seconds
            while _time.time() < end:
                data = q.get()
                if self.rec.AcceptWaveform(data):
                    got.append(json.loads(self.rec.Result()).get("text", ""))
            got.append(json.loads(self.rec.FinalResult()).get("text", ""))
        return " ".join(g for g in got if g).strip()

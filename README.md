# Max — PC version

A person living on your PC. Terminal only — no UI, no bloat. Speaks English
and Egyptian Arabic. **The entire brain is local** (Ollama): no API keys,
no accounts, no internet needed to think, zero scripted replies.

## One-time setup

1. Install Ollama: https://ollama.com/download
2. In a terminal:
   ```
   ollama pull llama3.2
   ```
   (~2 GB download, one time. If your internet cuts, run the same command
   again — it resumes where it stopped.)
3. Python packages:
   ```
   pip install -r requirements.txt
   ```

## Run

```
python -m assistant.main --text     ← type to Max
python -m assistant.main            ← voice (mic + speakers)
```

If Ollama isn't running, Max tells you at startup and exits — nothing works
without the mind, by design. There are no scripted fallback lines.

## What Max can do

Everything goes through the mind — he decides, the body executes:

- Real conversation, opinions, jokes, in English or Egyptian Arabic
- Open any program or website ("open youtube", "refresh apps" re-scans)
- Search the web out loud (Wikipedia/DuckDuckGo, speech-length answers)
- Notes, memory (facts he keeps across sessions), timers, screenshots
- Volume, lock, sleep, shutdown (and cancel shutdown)
- **Builds his own new abilities as Python** when you ask for something new —
  saved to `~/.mobileai/skills/`, hot-loaded, no restart

## Shared memory (PC ↔ phone, zero third-party apps)

Both devices share one memory through a private GitHub Gist — GitHub is
already the system this project lives on, nothing else to install:

1. Create a token: https://github.com/settings/tokens → *Generate new token
   (classic)* → tick only the `gist` scope → copy it.
2. On the PC, create `C:\Users\<you>\.mobileai\sync.json`:
   ```json
   {"token": "github_pat_...", "gist_id": ""}
   ```
3. Start Max once — the private gist is created automatically and its id is
   written back into `sync.json`.
4. Copy the same file (with the filled `gist_id`) onto the phone's app data.

While online, each device syncs every 5 minutes. Merge rule: newest edit
wins per fact — offline changes are never lost.

# PC Version — Mobile AI on your computer

Same assistant as the phone app. Same brain, same memory, same personality —
new body: your Windows PC.

## Quick start (5 minutes)

1. Install [Python 3.11+](https://www.python.org/downloads/) — check "Add Python to PATH" during install.
2. Open Command Prompt in this folder and run:
   ```
   pip install -r requirements.txt
   python -m assistant.main --text
   ```
3. Type commands. No microphone needed. Example:
   ```
   you> what time is it
   you> note that buy milk
   you> learn that pizza time means set a timer for 30 minutes
   ```

## Voice mode (the real Jarvis)

```
pip install pyaudio pycaw
python -m assistant.main
```
Say **"hey Mobile AI"** (or the name you taught him) → beep → command.
The first run downloads the voice model (~40 MB, one time).

## What he can do on PC

- Open programs: "open chrome", "open calculator", "open spotify"
- Answer questions out loud (web search, screen untouched)
- Timers, reminders, notes, memory ("remember that X is Y")
- Math, unit conversion, time, date, system info
- Lock / sleep / shut down the PC by voice (30-second cancel window)
- Volume up / down / mute (needs `pip install pycaw`)
- Learn new skills: "learn that X means Y"
- **Phone link**: watch for commands sent from your phone (see below)

## The phone link (Jarvis mode)

The PC watches `link/inbox.json` in this repo. Your phone writes a command
there; the PC executes it and replies to `link/outbox.json`.

Run on the PC:
```
set GITHUB_TOKEN=your_token
python -m assistant.link
```

## Same memory as the phone

He stores skills, memory and notes in `~/.mobileai/` using the same file
formats as the Android app — copy those files over and the PC knows
everything the phone knows.

## Give it a mind (LLM, optional)

Without setup the assistant runs on fast built-in reflexes. To make it understand
anything you say — not just commands — create `C:\Users\<you>\.mobileai\mind.json`:

```json
{
  "provider": "groq",
  "model": "llama-3.3-70b-versatile",
  "api_key": "gsk_your_key_here"
}
```

- **Groq (recommended for slow internet)** — free key from
  [console.groq.com](https://console.groq.com). Only tiny text goes online
  (kilobytes per question), answers come back in under a second.
- **Ollama (fully offline, unlimited)** — install from [ollama.com](https://ollama.com),
  run `ollama pull llama3.2`, then use:

```json
{
  "provider": "ollama",
  "model": "llama3.2"
}
```

Once `mind.json` exists the brain uses it automatically for anything the reflexes
don't recognize. It can speak naturally AND act: it emits action tags like
`[[open:chrome]]`, `[[note:buy milk]]`, `[[timer:10:tea]]`, `[[remember:k=v]]`,
`[[volume:down]]`, `[[screenshot]]` — the body executes them.

## Self-building skills

When the mind is on, Max can write his own Python skills — no restart, no code from you:

```
you> I want you to be able to cheer me up
Max> Done — I wrote a "hype" skill and ran it: Let's go! You've got this.
you> what built skills do you have
Max> I built these skills myself: hype.
```

Skills live in `C:\Users\<you>\.mobileai\skills\` as plain `.py` files, each
defining `handle(arg, brain)` that returns what Max says. Edit them yourself too —
they hot-reload on the next use. `run skill <name>`, `delete skill <name>`,
`where are your files` work as spoken commands.

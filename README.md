# itts — Text to MP3

A small FastAPI service that converts text to MP3 with selectable voices, plus a
vanilla HTML/JS single-page frontend.

## Features

- Open self-registration, login/logout, change password (JWT + bcrypt)
- Per-user storage on disk; each conversion is a directory containing
  `<id>.txt` and `<id>.mp3`
- Card-based home view with play / download / edit / delete (with confirmation)
- Generator page with text input, voice selection, voice preview, and inline
  playback after generation
- Pluggable TTS backend via an abstract base class; the bundled implementation
  uses Microsoft Edge's online TTS via [`edge-tts`](https://github.com/rany2/edge-tts).

## Layout

```
app/        FastAPI backend
web/        Static SPA (HTML + CSS + JS, no build step)
data/       Runtime data (users.json, users/<name>/<id>/, voices/)
```

## Quick start

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/).

```bash
cd /repo/guolinp/memex/itts
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://localhost:8000/`. First visit takes you to the login screen with
a "Register" tab.

### Configuration

Copy `.env.example` to `.env` and fill in values you care about. If `JWT_SECRET`
is empty, the server generates a random one at startup (dev only) — set a stable
value for any persistent deployment so existing tokens stay valid across restarts.

## Storage layout

```
data/
  users.json
  voices/
    voice_<voice_id>.mp3   # cached preview clip per voice (lazily generated)
  users/
    <username>/
      <id16>/
        <id16>.txt         # original text
        <id16>.mp3         # synthesized audio
```

Each item directory contains exactly two files. `<id16>` is a 16-character
URL-safe random ID.

## TTS backends

Two backends ship out of the box. Pick one with `TTS_BACKEND` in `.env`.

### `edge` (default)

[`edge-tts`](https://github.com/rany2/edge-tts) — Microsoft Edge's free online
TTS service. No API key, no model download. Requires outbound HTTPS / WebSocket
to `speech.platform.bing.com`.

Curated voices (16 total):

| Group        | Voices                                       |
|--------------|----------------------------------------------|
| 普通话       | 晓晓, 云希, 云扬, 晓伊                       |
| 中国方言     | 晓北 (东北话), 晓妮 (陕西话)                 |
| 粤语         | 曉曼, 雲龍                                   |
| 台湾国语     | 曉臻, 雲哲                                   |
| 日本語       | Nanami, Keita                                |
| 한국어       | SunHi, InJoon                                |
| US English   | Jenny, Guy                                   |

### `orpheus` (local, optional)

Local English-only TTS via [Orpheus-TTS](https://github.com/canopyai/Orpheus-TTS)
running under [Ollama](https://ollama.com) plus the
[SNAC](https://github.com/hubertsiuzdak/snac) neural audio codec. No external
network calls during synthesis, but ships with hefty prerequisites.

**Prerequisites**

```bash
# 1. Install heavy Python deps (torch, snac, lameenc, numpy)
uv sync --extra orpheus

# 2. Run the Ollama daemon and pull the Orpheus model
ollama serve &
ollama pull sematre/orpheus:ft-en-3b-q8_0

# 3. Switch backend
echo 'TTS_BACKEND=orpheus' >> .env
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

On first synthesis the SNAC 24 kHz decoder (~200 MB) is downloaded from
HuggingFace and cached. Voices: `tara`, `leah`, `jess`, `mia`, `zoe`, `leo`,
`dan`, `zac`. Throughput depends on whether Ollama is on CPU vs CUDA.

Tunable settings (`.env`):

| Setting | Default | Purpose |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434/v1/completions` | Ollama OpenAI-compat endpoint. |
| `ORPHEUS_MODEL` | `sematre/orpheus:ft-en-3b-q8_0` | Quantized Orpheus model tag. |
| `ORPHEUS_SNAC_PATH` | `hubertsiuzdak/snac_24khz` | SNAC decoder; sample rate auto-detected from its config. |
| `ORPHEUS_TEMPERATURE` | `0.6` | Generation temperature. |
| `ORPHEUS_TRIM_SILENCE_THRESHOLD` | `0.012` | Strips leading/trailing low-amplitude padding the model often emits. Set `0` to disable. |
| `ORPHEUS_SPEED_FACTOR` | `1.0` | Playback speed multiplier. `1.15` ≈ 15% faster (also raises pitch slightly). |

**If the audio still sounds too slow**: keep silence trimming on (default
removes ~500-800 ms of dead air per utterance) and bump
`ORPHEUS_SPEED_FACTOR` to `1.1`–`1.2`. Orpheus tends to add long tail
padding, and `tara` / `mia` voices are naturally slower-paced than
`leo` / `zac`.

### Adding another backend

Implement `app.tts.base.AbstractTTS`, register it under a new key in
`app/tts/registry.py`, and set `TTS_BACKEND` in `.env` accordingly.

## API summary

```
POST /api/auth/register
POST /api/auth/login              (form-encoded)
POST /api/auth/change-password
GET  /api/auth/me

GET  /api/voices
GET  /api/voices/{voice_id}/preview

GET    /api/items
POST   /api/items                  {text, voice_id}
GET    /api/items/{id}
PUT    /api/items/{id}             {text, voice_id}
DELETE /api/items/{id}
GET    /api/items/{id}/audio
```

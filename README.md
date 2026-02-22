# ttspy

Your text has things to say. Let it.

ttspy turns text files into spoken audio through ElevenLabs and Google Cloud TTS — same interface, your choice of voice. It handles the unglamorous parts: stripping markdown, normalizing `$18,440` into words a voice engine won't butcher, chunking long documents at paragraph boundaries so prosody doesn't fall off a cliff mid-sentence.

## Quick start

```bash
uv sync
```

Set at least one provider key:

```bash
export ELEVEN_API_KEY="..."
# or
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/credentials.json"
```

Then:

```bash
# What can this thing do?
tts providers

# Browse voices
tts -p google voices --language en-US
tts voices --search "aria"

# Kick the tires
tts test JjBhfJVAfOjsOoOdssMk

# The real deal — feed it a file, get audio back
tts generate article.md output/ --voice JjBhfJVAfOjsOoOdssMk
```

## Providers

| Provider | Models | Notable features |
|---|---|---|
| **ElevenLabs** | eleven_multilingual_v2, eleven_turbo_v2_5 | Prosody context (previous/next chunk awareness) |
| **Google Cloud TTS** | Chirp 3 HD, Gemini | Voice prompts for emotional/style control |

The client adapts automatically — prosody context only goes to ElevenLabs, voice prompts only to Gemini. You don't manage the differences, the adapter does.

## What happens to your text

```
markdown → strip formatting → normalize speech (caps, currency, symbols) → chunk → TTS
```

The pipeline turns this:

> **§12.3** — COVERAGE LIMITS FOR WILDFIRE+LIABILITY v2.1

Into something a voice engine can actually read:

> Section 12.3 — Coverage Limits For Wildfire and Liability version 2.1

## As a library

```python
from tts.client import TTSClient

client = TTSClient(provider="elevenlabs")

# List voices
voices = client.list_voices(search="british")

# Generate audio
result = client.generate_audio(
    text="The parrot is no more.",
    voice_id="JjBhfJVAfOjsOoOdssMk",
)

with open("parrot.mp3", "wb") as f:
    f.write(result.audio_data)

# Or hand it a whole file — chunking and stitching handled
client.generate_file(
    text_path="manuscript.md",
    output_path="manuscript.mp3",
    voice_id="JjBhfJVAfOjsOoOdssMk",
)
```

## Adding a provider

1. Subclass `BaseTTSProvider` in `src/tts/providers/`
2. Implement `name`, `capabilities`, `generate_audio`, `list_voices`
3. Register it in `providers/__init__.py`

That's it. The client and CLI pick it up automatically.

## Development

```bash
just build       # install dependencies
just test        # run tests
just coverage    # tests + coverage report
```

Tests use mocks throughout — no API keys needed, no network calls made.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) for package management
- An API key for at least one provider

## License

See repository for license details.

# ttspy

Your text has things to say. Let it.

ttspy turns text files into spoken audio through ElevenLabs and Google (Cloud TTS and the Gemini API) — same interface, your choice of voice. It handles the unglamorous parts: stripping markdown, normalizing `$18,440` into words a voice engine won't butcher, chunking long documents at paragraph boundaries so prosody doesn't fall off a cliff mid-sentence.

## Quick start

```bash
uv sync
```

Set at least one provider key:

```bash
export ELEVENLABS_API_KEY="..."
export GOOGLE_API_KEY="..."   # or GOOGLE_APPLICATION_CREDENTIALS (Cloud TTS models only)
```

Then:

```bash
# What can this thing do?
tts providers

# Browse voices
tts -p google voices --language en-US
tts voices --search "aria"

# Kick the tires
tts test JBFqnCBsd6RMkjVDRZzb
tts -p google test Kore --text "Hello world"

# The real deal — feed it a file, get audio back
tts generate article.md output/ --voice JBFqnCBsd6RMkjVDRZzb

# Check whether declared models still match what each provider's API exposes
tts audit
tts audit --provider elevenlabs --format json
tts audit --strict   # exit 1 on drift (for CI)
```

`tts test` and `tts generate` log each request (model, voice, text size, duration) to `usage.jsonl` in the current folder.

## Providers

| Provider | Models | Notable features |
|---|---|---|
| **ElevenLabs** | eleven_v4 (default), eleven_v3, eleven_multilingual_v2, eleven_flash_v2_5, eleven_flash_v2 | Prosody context (previous/next chunk awareness); speaking speed |
| **Google**, Gemini API | gemini-3.8-flash-tts, gemini-3.8-flash-lite-tts | Style prompts; WAV output only; needs just `GOOGLE_API_KEY` |
| **Google**, Cloud TTS | chirp3-hd (default), gemini-2.5-flash-tts, gemini-2.5-pro-tts, gemini-2.5-flash-lite-preview-tts | Style prompts for the Gemini models, which need the `aiplatform.endpoints.predict` permission |

The client adapts automatically — prosody context only goes to ElevenLabs, voice prompts to Gemini. You don't manage the differences, the adapter does.

## Configuring models

TTS providers ship new models faster than this library gets released, so the model lists above aren't hardcoded — they live in [`src/tts/model_config.yaml`](src/tts/model_config.yaml):

```yaml
providers:
  google:
    default_model: chirp3-hd
    models: [chirp3-hd, gemini-3.8-flash-tts]
  # elevenlabs …
```

To add or switch a model, edit that file — no code change. Point `$TTSPY_MODEL_CONFIG` at your own file to override the packaged one:

```bash
export TTSPY_MODEL_CONFIG=/path/to/model_config.yaml
```

Anything you omit (a provider, a key, the whole file) falls back to the built-in defaults baked into each provider, so a partial config is always safe. Run `tts audit` to see when a list has drifted from what a provider's live API actually exposes, then reconcile by editing the YAML. Only `models` and `default_model` are configurable; audio formats and feature flags track the SDK and stay in code.

## What happens to your text

```
markdown → strip formatting → normalize speech (caps, currency, symbols) → chunk → TTS
```

The pipeline turns this:

> **§12.3** — COVERAGE LIMITS FOR WILDFIRE+LIABILITY v2.1

Into something a voice engine can actually read:

> Section 12.3 — Coverage Limits For Wildfire and Liability version 2.1

Chunks stay within the provider's limit per request, in the unit the provider counts: 4,000 bytes for Google, 5,000 characters for ElevenLabs. Splits fall between paragraphs, then sentences, and only inside a sentence if it is too long on its own.

`generate_file` joins the chunks into one file for MP3, WAV and raw PCM. `OGG_OPUS`, `MULAW` and `ALAW` can't be joined: a text that needs several chunks raises a `ValueError` before anything is sent.

## As a library

ttspy is not on PyPI; the `ttspy` listed there is a different project. Install it from GitHub:

```bash
uv add git+https://github.com/jdinkla/ttspy.git --tag v0.4.1
```

```python
from tts.client import TTSClient

client = TTSClient(provider="elevenlabs")

# List voices
voices = client.list_voices(search="british")

# Generate audio
result = client.generate_audio(
    text="The parrot is no more.",
    voice_id="JBFqnCBsd6RMkjVDRZzb",
)

with open("parrot.mp3", "wb") as f:
    f.write(result.audio_data)

# Or hand it a whole file — chunking and stitching handled
client.generate_file(
    text_path="manuscript.md",
    output_path="manuscript.mp3",
    voice_id="JBFqnCBsd6RMkjVDRZzb",
)
```

### Speaking speed

`generate_audio` and `synthesize_script` take `speed` (ElevenLabs only, 1.0 = normal, 0.7 to 1.2):

```python
result = client.generate_audio(
    text="The parrot is no more.",
    voice_id="JBFqnCBsd6RMkjVDRZzb",
    model_id="eleven_multilingual_v2",
    speed=0.8,
)
```

- The voice's other settings are kept. They are read first, which costs one
  extra request per call.
- Tested with `eleven_multilingual_v2`, not yet with the default `eleven_v4`.
- Google raises a `ValueError`. `generate_file` and the CLI have no `speed` yet.

### A script with timing

When you need to know *when* each line is spoken (narration that drives a
video, a two-host episode with a transcript), synthesize the script line by
line into one WAV track:

```python
from pathlib import Path
from tts import ScriptLine, TTSClient, synthesize_script

client = TTSClient(provider="google")
track = synthesize_script(
    client,
    [
        ScriptLine("Welcome back.", label="intro", pause_after_s=0.6),
        ScriptLine("Today: parrots.", label="topic", prompt="dry, deadpan"),
        ScriptLine("Pining for the fjords?", voice_id="Kore", label="host2"),
    ],
    voice_id="Charon",
    segments_dir=Path("out/segments"),
    output_path=Path("out/episode.wav"),
)
for line in track.lines:
    print(line.label, line.start_s, line.duration_s)
```

- Each line is its own request, so durations are measured, not estimated.
  Neighbouring lines go along as prosody context (ElevenLabs).
- Segments are cached by a hash of what decides the audio (provider, model,
  voice, text, prompt, and `speed` if set): edit one line and only that line is synthesized
  again; a fully cached run needs no API key. The old take is removed only when
  the new one has arrived, so a failed request loses nothing.
- Leading/trailing silence is trimmed (`SilenceTrim`, default -45.2 dBFS with
  a 40 ms margin; `trim=None` turns it off), so `pause_after_s` is the gap
  you actually hear.
- The output format must produce WAV: `LINEAR16` (Google),
  `wav_24000` (ElevenLabs; `wav_44100` and up need its Pro tier).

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
just lint        # ruff
```

Tests use mocks throughout — no API keys needed, no network calls made.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) for package management
- An API key for at least one provider

## License

[MIT](LICENSE)

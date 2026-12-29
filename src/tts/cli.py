"""Command-line interface for text-to-speech."""

import argparse
import json
import sys
from pathlib import Path

from .client import TTSClient, audio_path_for
from .providers import get_provider, list_providers

DEFAULT_USAGE_LOG = Path("usage.jsonl")


def providers_command(args: argparse.Namespace) -> int:
    """Handle the providers command."""
    for name in list_providers():
        try:
            provider = get_provider(name)
            caps = provider.capabilities
            prompt_support = "yes" if caps.supports_voice_prompt else "no"
            prosody_support = "yes" if caps.supports_prosody_context else "no"
            print(f"\n{name}")
            print(f"  Models:          {', '.join(caps.models)}")
            print(f"  Default model:   {caps.default_model}")
            print(f"  Audio formats:   {', '.join(caps.audio_formats)}")
            print(f"  Max text length: {caps.max_text_length} {caps.text_length_unit}")
            print(f"  Voice prompt:    {prompt_support}")
            print(f"  Prosody context: {prosody_support}")
        except Exception:
            print(f"\n{name}")
            print("  (API key not configured)")
    return 0


def voices_command(args: argparse.Namespace) -> int:
    """Handle the voices command."""
    try:
        client = TTSClient(provider=args.provider)
        voices = client.list_voices(
            search=args.search,
            language_code=getattr(args, "language", None),
        )

        if not voices:
            print("No voices found.")
            return 0

        for v in voices:
            labels_str = ", ".join(f"{k}={val}" for k, val in v.labels.items()) if v.labels else ""
            lang_str = ", ".join(v.language_codes) if v.language_codes else ""
            extra = f"  {lang_str}" if lang_str else ""
            print(f"  {v.name:<25} {v.voice_id:<25} {v.category or '':<12} {labels_str}{extra}")

        print(f"\n{len(voices)} voice(s) found.")
        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def test_command(args: argparse.Namespace) -> int:
    """Handle the test command."""
    output_path = Path(args.output)

    try:
        client = TTSClient(provider=args.provider, usage_log=DEFAULT_USAGE_LOG)
        print(f"Generating test audio for voice {args.voice_id} ({args.provider})...")

        model = args.model if args.model else None
        result = client.generate_audio(
            text=args.text,
            voice_id=args.voice_id,
            model_id=model,
            prompt=getattr(args, "prompt", None),
            language_code=getattr(args, "language", None),
        )

        output_path = audio_path_for(output_path, result.audio_data)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(result.audio_data)

        print(f"Test audio saved to: {output_path}")
        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def generate_command(args: argparse.Namespace) -> int:
    """Handle the generate command."""
    text_path = Path(args.text_file)
    output_dir = Path(args.output_dir)

    if not text_path.exists():
        print(f"Error: File not found: {text_path}", file=sys.stderr)
        return 1

    output_path = output_dir / args.filename

    try:
        client = TTSClient(provider=args.provider, usage_log=DEFAULT_USAGE_LOG)
        model = args.model if args.model else None
        client.generate_file(
            text_path=text_path,
            output_path=output_path,
            voice_id=args.voice,
            model_id=model,
            prompt=getattr(args, "prompt", None),
            language_code=getattr(args, "language", None),
        )
        return 0

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def _audit_one_provider(name: str) -> dict:
    """Audit a single provider: compare declared models vs live API."""
    entry: dict = {"provider": name}
    try:
        provider = get_provider(name)
    except Exception as e:
        entry["error"] = f"could not construct: {e}"
        return entry

    entry["declared_models"] = list(provider.capabilities.models)
    entry["default_model"] = provider.capabilities.default_model

    try:
        live_models = provider.list_models()
    except Exception as e:
        entry["live_models"] = None
        entry["live_models_error"] = str(e)
        return entry

    entry["live_models"] = live_models
    if live_models is not None:
        declared = set(entry["declared_models"])
        live = set(live_models)
        entry["added"] = sorted(live - declared)
        entry["removed"] = sorted(declared - live)
        entry["drift"] = bool(entry["added"] or entry["removed"])
    else:
        entry["drift"] = False

    try:
        voices = provider.list_voices()
        entry["live_voice_count"] = len(voices)
    except Exception as e:
        entry["live_voice_count"] = None
        entry["live_voices_error"] = str(e)

    return entry


def _print_audit_table(report: list[dict]) -> None:
    for entry in report:
        name = entry["provider"]
        print(f"\n{name}")
        if "error" in entry:
            print(f"  ({entry['error']})")
            continue
        declared = entry.get("declared_models", [])
        print(f"  Declared models: {', '.join(declared)}")
        print(f"  Default model:   {entry.get('default_model', '-')}")
        live = entry.get("live_models")
        if live is None:
            err = entry.get("live_models_error")
            if err:
                print(f"  Live models:     (error: {err})")
            else:
                print("  Live models:     (not available via API)")
        else:
            print(f"  Live models:     {', '.join(live) if live else '(none)'}")
            added = entry.get("added", [])
            removed = entry.get("removed", [])
            if added:
                print(f"  + Added (in live, not declared):   {', '.join(added)}")
            if removed:
                print(f"  - Removed (in declared, not live): {', '.join(removed)}")
            if not added and not removed:
                print("  No drift.")
        voice_count = entry.get("live_voice_count")
        if voice_count is not None:
            print(f"  Live voices:     {voice_count}")
        elif "live_voices_error" in entry:
            print(f"  Live voices:     (error: {entry['live_voices_error']})")


def audit_command(args: argparse.Namespace) -> int:
    """Handle the audit command — compare declared models/voices vs live API."""
    targets = [args.provider] if args.provider else list_providers()
    report = [_audit_one_provider(name) for name in targets]

    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        _print_audit_table(report)

    if args.strict:
        any_drift = any(entry.get("drift") for entry in report)
        return 1 if any_drift else 0
    return 0


def main() -> int:
    """Main entry point for the CLI."""
    parser = argparse.ArgumentParser(
        prog="tts",
        description="Multi-provider text-to-speech CLI",
    )
    parser.add_argument(
        "--provider", "-p",
        type=str,
        choices=list_providers(),
        default="elevenlabs",
        help="TTS provider (default: elevenlabs)",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # providers command
    subparsers.add_parser("providers", help="List available TTS providers and capabilities")

    # voices command
    voices_parser = subparsers.add_parser("voices", help="List available voices")
    voices_parser.add_argument(
        "--search",
        type=str,
        default=None,
        help="Search query to filter voices",
    )
    voices_parser.add_argument(
        "--language",
        type=str,
        default=None,
        help="Language code filter (e.g., en-US)",
    )

    # test command
    test_parser = subparsers.add_parser(
        "test", help="Generate a short test audio clip for a voice"
    )
    test_parser.add_argument("voice_id", type=str, help="Voice ID to test")
    test_parser.add_argument(
        "--text",
        type=str,
        default="Hello, this is a voice test. The quick brown fox jumps over the lazy dog.",
        help="Text to speak (default: short test sentence)",
    )
    test_parser.add_argument(
        "--output", "-o",
        type=str,
        default="test.mp3",
        help="Output file path (default: test.mp3; .wav for models that return WAV)",
    )
    test_parser.add_argument(
        "--model", "-m",
        type=str,
        default=None,
        help="Model ID (default: provider default)",
    )
    test_parser.add_argument(
        "--prompt",
        type=str,
        default=None,
        help="Emotional/style prompt (Gemini models)",
    )
    test_parser.add_argument(
        "--language",
        type=str,
        default=None,
        help="Language code (e.g., en-US; Google only)",
    )

    # generate command
    gen_parser = subparsers.add_parser(
        "generate", help="Generate full audio from a text file"
    )
    gen_parser.add_argument("text_file", type=str, help="Path to the text file (.md or .txt)")
    gen_parser.add_argument("output_dir", type=str, help="Output directory for the audio file")
    gen_parser.add_argument(
        "--voice", "-v",
        type=str,
        required=True,
        help="Voice ID to use",
    )
    gen_parser.add_argument(
        "--model", "-m",
        type=str,
        default=None,
        help="Model ID (default: provider default)",
    )
    gen_parser.add_argument(
        "--filename",
        type=str,
        default="audio.mp3",
        help="Output filename (default: audio.mp3; .wav for models that return WAV)",
    )
    gen_parser.add_argument(
        "--prompt",
        type=str,
        default=None,
        help="Emotional/style prompt (Gemini models)",
    )
    gen_parser.add_argument(
        "--language",
        type=str,
        default=None,
        help="Language code (e.g., en-US; Google only)",
    )

    # audit command
    audit_parser = subparsers.add_parser(
        "audit",
        help="Compare declared models/voices against each provider's live API",
    )
    audit_parser.add_argument(
        "--provider",
        type=str,
        choices=list_providers(),
        default=None,
        help="Limit audit to a single provider (default: all)",
    )
    audit_parser.add_argument(
        "--format",
        choices=["table", "json"],
        default="table",
        help="Output format (default: table)",
    )
    audit_parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any provider has drift",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "providers":
        return providers_command(args)

    if args.command == "voices":
        return voices_command(args)

    if args.command == "test":
        return test_command(args)

    if args.command == "generate":
        return generate_command(args)

    if args.command == "audit":
        return audit_command(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())

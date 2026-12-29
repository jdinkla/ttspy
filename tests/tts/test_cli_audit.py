"""Tests for the `tts audit` CLI subcommand."""

import json
from unittest.mock import MagicMock, patch

from tts import cli
from tts.models import ProviderCapabilities


def _make_provider(declared: list[str], live: list[str] | None, voice_count: int = 5):
    p = MagicMock()
    p.capabilities = ProviderCapabilities(
        models=declared,
        default_model=declared[0],
        audio_formats=["mp3"],
        default_audio_format="mp3",
        max_text_length=4000,
        text_length_unit="bytes",
        supports_prosody_context=False,
        supports_voice_prompt=False,
        supports_ssml=False,
    )
    p.list_models.return_value = live
    p.list_voices.return_value = [MagicMock() for _ in range(voice_count)]
    return p


class TestAuditOneProvider:
    def test_no_drift(self):
        prov = _make_provider(declared=["a", "b"], live=["a", "b"])
        with patch("tts.cli.get_provider", return_value=prov):
            entry = cli._audit_one_provider("fake")
        assert entry["drift"] is False
        assert entry["added"] == []
        assert entry["removed"] == []

    def test_drift_added(self):
        prov = _make_provider(declared=["a"], live=["a", "b"])
        with patch("tts.cli.get_provider", return_value=prov):
            entry = cli._audit_one_provider("fake")
        assert entry["drift"] is True
        assert entry["added"] == ["b"]
        assert entry["removed"] == []

    def test_drift_removed(self):
        prov = _make_provider(declared=["a", "b"], live=["a"])
        with patch("tts.cli.get_provider", return_value=prov):
            entry = cli._audit_one_provider("fake")
        assert entry["drift"] is True
        assert entry["added"] == []
        assert entry["removed"] == ["b"]

    def test_live_models_unavailable(self):
        prov = _make_provider(declared=["a"], live=None)
        with patch("tts.cli.get_provider", return_value=prov):
            entry = cli._audit_one_provider("fake")
        assert entry["live_models"] is None
        assert entry["drift"] is False

    def test_provider_construction_error(self):
        with patch("tts.cli.get_provider", side_effect=ValueError("no key")):
            entry = cli._audit_one_provider("fake")
        assert "error" in entry
        assert "no key" in entry["error"]

    def test_list_models_error_captured(self):
        prov = _make_provider(declared=["a"], live=None)
        prov.list_models.side_effect = RuntimeError("boom")
        with patch("tts.cli.get_provider", return_value=prov):
            entry = cli._audit_one_provider("fake")
        assert entry["live_models"] is None
        assert "boom" in entry["live_models_error"]


class TestAuditCommand:
    def _run(self, monkeypatch, capsys, argv: list[str]) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", argv)
        rc = cli.main()
        captured = capsys.readouterr()
        return rc, captured.out

    def test_json_format_emits_valid_json(self, monkeypatch, capsys):
        prov = _make_provider(declared=["m1"], live=["m1"])
        with patch("tts.cli.get_provider", return_value=prov):
            rc, out = self._run(
                monkeypatch, capsys,
                ["tts", "audit", "--provider", "elevenlabs", "--format", "json"],
            )
        assert rc == 0
        report = json.loads(out)
        assert isinstance(report, list)
        assert report[0]["provider"] == "elevenlabs"

    def test_table_format_human_readable(self, monkeypatch, capsys):
        prov = _make_provider(declared=["m1"], live=["m1"])
        with patch("tts.cli.get_provider", return_value=prov):
            rc, out = self._run(
                monkeypatch, capsys,
                ["tts", "audit", "--provider", "elevenlabs"],
            )
        assert rc == 0
        assert "Declared models" in out
        assert "No drift" in out

    def test_strict_exits_nonzero_on_drift(self, monkeypatch, capsys):
        prov = _make_provider(declared=["m1"], live=["m1", "m2"])
        with patch("tts.cli.get_provider", return_value=prov):
            rc, _ = self._run(
                monkeypatch, capsys,
                ["tts", "audit", "--provider", "elevenlabs", "--strict"],
            )
        assert rc == 1

    def test_strict_exits_zero_without_drift(self, monkeypatch, capsys):
        prov = _make_provider(declared=["m1"], live=["m1"])
        with patch("tts.cli.get_provider", return_value=prov):
            rc, _ = self._run(
                monkeypatch, capsys,
                ["tts", "audit", "--provider", "elevenlabs", "--strict"],
            )
        assert rc == 0

    def test_all_providers_when_no_filter(self, monkeypatch, capsys):
        prov = _make_provider(declared=["m1"], live=["m1"])
        with patch("tts.cli.get_provider", return_value=prov):
            rc, out = self._run(
                monkeypatch, capsys,
                ["tts", "audit", "--format", "json"],
            )
        assert rc == 0
        report = json.loads(out)
        names = [e["provider"] for e in report]
        assert set(names) == {"elevenlabs", "google"}


class TestPrintAuditTable:
    def test_renders_added_and_removed(self, capsys):
        report = [{
            "provider": "fake",
            "declared_models": ["a", "b"],
            "default_model": "a",
            "live_models": ["a", "c"],
            "added": ["c"],
            "removed": ["b"],
            "drift": True,
            "live_voice_count": 7,
        }]
        cli._print_audit_table(report)
        out = capsys.readouterr().out
        assert "+ Added" in out and "c" in out
        assert "- Removed" in out and "b" in out
        assert "Live voices:     7" in out

    def test_renders_no_drift(self, capsys):
        report = [{
            "provider": "fake",
            "declared_models": ["a"],
            "default_model": "a",
            "live_models": ["a"],
            "added": [],
            "removed": [],
            "drift": False,
            "live_voice_count": 1,
        }]
        cli._print_audit_table(report)
        assert "No drift" in capsys.readouterr().out

    def test_renders_unavailable_live_models(self, capsys):
        report = [{
            "provider": "google",
            "declared_models": ["chirp3-hd"],
            "default_model": "chirp3-hd",
            "live_models": None,
            "drift": False,
        }]
        cli._print_audit_table(report)
        assert "not available via API" in capsys.readouterr().out

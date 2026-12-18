import subprocess

from office_api import deck_preview


def test_render_timeout_uses_environment_value(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_API_RENDER_TIMEOUT_S", "45")
    assert deck_preview._render_timeout() == 45


def test_convert_uses_configured_timeout(monkeypatch, tmp_path):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setenv("FUSION_OFFICE_API_RENDER_TIMEOUT_S", "45")
    monkeypatch.setattr(deck_preview.subprocess, "run", fake_run)
    try:
        deck_preview._convert_blocking("soffice", tmp_path / "deck.pptx", tmp_path / "out", 96)
    except deck_preview.RenderPoolUnavailableError:
        pass
    assert calls == [45]

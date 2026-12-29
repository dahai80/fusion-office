import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from office_api import deck_preview


def _zip_bytes(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _rels_xml(entries: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + entries
        + "</Relationships>"
    ).encode()


def test_sanitize_strips_macro_parts_and_external_rels(tmp_path):
    source = tmp_path / "deck.pptx"
    source.write_bytes(
        _zip_bytes(
            {
                "[Content_Types].xml": b"<Types/>",
                "ppt/slides/slide1.xml": b"<sld/>",
                "ppt/vbaProject.bin": b"MACRO-PAYLOAD",
                "Basic/Module1.xba": b"basic-code",
                "Scripts/python/macro.py": b"script-code",
                "ppt/slides/_rels/slide1.rels": _rels_xml(
                    '<Relationship Id="r1" Type="http://x/image" Target="media/pic.png"/>'
                    '<Relationship Id="r2" Type="http://x/image" TargetMode="External" Target="http://169.254.169.254/latest"/>'
                ),
            }
        )
    )
    sanitized = deck_preview._sanitize_pptx(source, tmp_path / "work")
    with zipfile.ZipFile(sanitized) as zf:
        names = zf.namelist()
        rels = zf.read("ppt/slides/_rels/slide1.rels").decode()
    assert "ppt/vbaProject.bin" not in names
    assert not any(name.startswith(("Basic/", "Scripts/")) for name in names)
    assert "media/pic.png" in rels
    assert "169.254.169.254" not in rels
    assert 'TargetMode="External"' not in rels


def test_prepare_profile_disables_macro_execution(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    deck_preview._prepare_profile(profile)
    xcu = (profile / "user" / "registrymodifications.xcu").read_text()
    assert "DisableMacrosExecution" in xcu
    assert ">true<" in xcu


def test_soffice_command_carries_safety_flags(tmp_path):
    command = deck_preview._soffice_command(
        "soffice", tmp_path / "profile", tmp_path / "in" / "deck.pptx", tmp_path / "out"
    )
    for flag in ("--headless", "--norestore", "--nolockcheck", "--nofirststartwizard"):
        assert flag in command
    assert any(str(flag).startswith("-env:UserInstallation=") for flag in command)
    assert command[-1] == str(tmp_path / "in" / "deck.pptx")


def test_run_sandboxed_kills_process_group_on_timeout(tmp_path):
    marker = f"fusion-test-sleep-{os.getpid()}"
    command = ["/bin/sh", "-c", f"exec sleep 12345 #{marker}"]
    with pytest.raises(deck_preview.RenderPoolUnavailableError) as exc:
        deck_preview._run_sandboxed(command, 0.5)
    assert getattr(exc.value, "pgid", None) is not None
    try:
        os.killpg(exc.value.pgid, 0)
        killed = False
    except ProcessLookupError:
        killed = True
    assert killed, "process group survived the timeout kill"


def test_memory_floor_queues_until_available(monkeypatch):
    sequence = [100, 100, deck_preview.MEMORY_FLOOR_BYTES + 1]
    monkeypatch.setattr(deck_preview, "_available_memory_bytes", lambda: sequence.pop(0))
    monkeypatch.setattr(deck_preview, "_MEMORY_POLL_S", 0.01)
    assert deck_preview._await_memory_floor(5) is True
    assert sequence == []


def test_memory_floor_times_out_loud(monkeypatch):
    monkeypatch.setattr(deck_preview, "_available_memory_bytes", lambda: 1)
    monkeypatch.setattr(deck_preview, "_MEMORY_POLL_S", 0.01)
    assert deck_preview._await_memory_floor(0.05) is False


def test_memory_floor_skips_when_unknown(monkeypatch):
    monkeypatch.setattr(deck_preview, "_available_memory_bytes", lambda: None)
    assert deck_preview._await_memory_floor(1) is True


def test_parse_meminfo_prefers_memavailable():
    text = (
        "MemTotal:       3919000 kB\n"
        "MemFree:         223000 kB\n"
        "MemAvailable:   1977000 kB\n"
        "Buffers:         100000 kB\n"
    )
    assert deck_preview._parse_meminfo_available_bytes(text) == 1977000 * 1024


def test_parse_meminfo_falls_back_to_free_plus_reclaimable():
    text = (
        "MemTotal:  1000000 kB\n"
        "MemFree:    223000 kB\n"
        "Buffers:     50000 kB\n"
        "Cached:     300000 kB\n"
    )
    assert deck_preview._parse_meminfo_available_bytes(text) == (223000 + 50000 + 300000) * 1024


def test_parse_meminfo_garbage_returns_none():
    assert deck_preview._parse_meminfo_available_bytes("not a meminfo") is None


def test_available_memory_reads_proc_meminfo(tmp_path, monkeypatch):
    fake_proc = tmp_path / "meminfo"
    fake_proc.write_text("MemFree:  100 kB\nMemAvailable:  1977000 kB\n")
    monkeypatch.setattr(deck_preview, "_MEMINFO_PATH", fake_proc)
    monkeypatch.delenv("FUSION_OFFICE_API_RENDER_MEMORY_FLOOR_BYTES", raising=False)
    assert deck_preview._available_memory_bytes() == 1977000 * 1024


def test_convert_uses_configured_timeout(monkeypatch, tmp_path):
    calls = []

    def fake_run(command, timeout_s):
        calls.append(timeout_s)
        if "--convert-to" in command:
            pdf = tmp_path / "out" / (os.path.basename(str(command[-1])).rsplit(".", 1)[0] + ".pdf")
            pdf.write_bytes(b"%PDF-1.4 fake")
        elif "pdftoppm" in command:
            # Stub the rasterizer too: CI runners have no poppler and the
            # timeout under test belongs to the runner contract, not to
            # pdftoppm's presence.
            png = Path(str(command[-1]) + "-1.png")
            png.write_bytes(b"\x89PNG fake")

    real_which = shutil.which
    monkeypatch.setattr(
        deck_preview.shutil, "which",
        lambda name: "/usr/bin/pdftoppm" if name == "pdftoppm" else real_which(name),
    )
    monkeypatch.setenv("FUSION_OFFICE_API_RENDER_TIMEOUT_S", "45")
    monkeypatch.setattr(deck_preview, "_run_sandboxed", fake_run)
    source = tmp_path / "deck.pptx"
    source.write_bytes(_zip_bytes({"[Content_Types].xml": b"<Types/>", "ppt/slides/slide1.xml": b"<sld/>"}))
    deck_preview._convert_blocking("soffice", source, tmp_path / "out", 96)
    assert calls == [45, 45]


def test_memory_floor_blocks_convert(monkeypatch, tmp_path):
    monkeypatch.setattr(deck_preview, "_available_memory_bytes", lambda: 1)
    monkeypatch.setattr(deck_preview, "_MEMORY_POLL_S", 0.01)
    source = tmp_path / "deck.pptx"
    source.write_bytes(_zip_bytes({"[Content_Types].xml": b"<Types/>"}))
    with pytest.raises(deck_preview.RenderPoolUnavailableError, match="memory"):
        deck_preview._convert_blocking("soffice", source, tmp_path / "out", 96, memory_wait_s=0.05)


def test_concurrent_renders_use_distinct_profiles(tmp_path, monkeypatch):
    import threading

    profiles = []
    real_mkdtemp = deck_preview.tempfile.mkdtemp

    def spy_mkdtemp(*args, **kwargs):
        path = real_mkdtemp(*args, **kwargs)
        profiles.append(path)
        return path

    def fake_run(command, timeout_s):
        if "--convert-to" in command:
            out_dir = os.path.basename(str(command[-2]))
            pdf = tmp_path / out_dir / "deck.pdf"
            pdf.write_bytes(b"%PDF-1.4 fake")

    monkeypatch.setattr(deck_preview.tempfile, "mkdtemp", spy_mkdtemp)
    monkeypatch.setattr(deck_preview, "_run_sandboxed", fake_run)
    monkeypatch.setattr(deck_preview, "_await_memory_floor", lambda timeout_s: True)

    def render(index: int) -> None:
        source = tmp_path / f"deck{index}.pptx"
        source.write_bytes(_zip_bytes({"[Content_Types].xml": b"<Types/>"}))
        deck_preview._convert_blocking("soffice", source, tmp_path / f"out{index}", 96)

    threads = [threading.Thread(target=render, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    assert len(profiles) == 4
    assert len(set(profiles)) == 4

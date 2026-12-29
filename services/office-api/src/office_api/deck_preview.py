# Preview renderer (spec render_preview): LibreOffice headless -> pdf ->
# png per page, cached by (revision, slide content hash, dpi). The pool is
# absent on hosts without soffice and the route must say so with 503.
# Pool: asyncio.Semaphore(2), 60s default cap, throwaway profile dir per call.
# Issue #144 hardening: macros execution disabled in the throwaway profile,
# macro/script parts and external relationships stripped from the input zip,
# process-group kill on timeout, 1 GiB memory floor with queueing, and a
# network namespace wrapper on Linux when unshare is available.
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

log = logging.getLogger("office_api.deck_preview")

RENDER_TIMEOUT_S = int(os.environ.get("FUSION_OFFICE_API_RENDER_TIMEOUT_S", "60"))
MAX_WORKERS = 2
MAX_DPI = 200
ALLOWED_DPI = {96, 150, 200}
PROFILE_PREFIX = "fusion_lo_profile_"
MEMORY_FLOOR_BYTES = int(os.environ.get("FUSION_OFFICE_API_RENDER_MEMORY_FLOOR_BYTES", str(1 << 30)))
_MEMORY_POLL_S = 0.25

_RELS_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_EXTERNAL_TARGET_SCHEMES = ("http://", "https://", "file://", "ftp://", "ftps://")

MACRO_DISABLE_XCU = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<oor:items xmlns:oor="http://openoffice.org/2001/registry"'
    ' xmlns:xs="http://www.w3.org/2001/XMLSchema"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
    " <item oor:path=\"/org.openoffice.Office.Common/Security/Scripting\">"
    '<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>'
    "</item>\n"
    "</oor:items>\n"
)

_pool = asyncio.Semaphore(MAX_WORKERS)
_unshare_usable: bool | None = None


def _render_timeout() -> int:
    return int(os.environ.get("FUSION_OFFICE_API_RENDER_TIMEOUT_S", str(RENDER_TIMEOUT_S)))


class RenderPoolUnavailableError(Exception):
    def __init__(self, message: str, pgid: int | None = None) -> None:
        super().__init__(message)
        self.pgid = pgid


def soffice_binary() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    if sys.platform == "darwin":
        app_path = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        if Path(app_path).is_file():
            return app_path
    return None


_MEMINFO_PATH = Path("/proc/meminfo")


def _parse_meminfo_available_bytes(text: str) -> int | None:
    # Linux: SC_AVPHYS_PAGES approximates MemFree and excludes reclaimable
    # page cache, so a healthy host can look starved. /proc/meminfo's
    # MemAvailable is the value the floor check actually wants.
    values: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        fields = rest.split()
        if len(fields) >= 2 and fields[1] == "kB":
            try:
                values[key.strip()] = int(fields[0])
            except ValueError:
                continue
    if "MemAvailable" in values:
        return values["MemAvailable"] * 1024
    if {"MemFree", "Buffers", "Cached"} <= values.keys():
        return (values["MemFree"] + values["Buffers"] + values["Cached"]) * 1024
    return None


def _available_memory_bytes() -> int | None:
    try:
        parsed = _parse_meminfo_available_bytes(_MEMINFO_PATH.read_text())
    except OSError:
        parsed = None
    if parsed is not None:
        return parsed
    try:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (ValueError, OSError, AttributeError):
        log.warning("host available memory unknown; skipping render memory floor")
        return None


def _await_memory_floor(timeout_s: float) -> bool:
    # Issue #144: renders queue while the host has less than the memory
    # floor available; unknown memory fails soft. Returns False only when
    # the floor was never reached within the wait budget.
    deadline = time.monotonic() + timeout_s
    while True:
        available = _available_memory_bytes()
        if available is None or available >= MEMORY_FLOOR_BYTES:
            return True
        if time.monotonic() >= deadline:
            log.warning(
                "render memory floor not met: available=%d floor=%d waited=%.1fs",
                available, MEMORY_FLOOR_BYTES, timeout_s,
            )
            return False
        time.sleep(_MEMORY_POLL_S)


def _strip_external_rels(data: bytes, part_name: str) -> bytes:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        log.warning("preview input has unparsable rels %s: %s", part_name, error)
        return data
    removed = 0
    for rel in list(root):
        if rel.get("TargetMode") == "External" and str(rel.get("Target", "")).startswith(_EXTERNAL_TARGET_SCHEMES):
            root.remove(rel)
            removed += 1
    if removed:
        log.warning("stripped %d external relationships from preview input %s", removed, part_name)
        return ET.tostring(root, xml_declaration=True, encoding="UTF-8")
    return data


def _sanitize_pptx(source: Path, work_dir: Path) -> Path:
    # Issue #144: macro/basic/script parts never reach soffice, and external
    # http(s)/file relationships (linked images, linked objects) are dropped
    # so a hostile deck cannot make the renderer fetch remote content.
    work_dir.mkdir(parents=True, exist_ok=True)
    target = work_dir / source.name
    stripped_parts = 0
    with zipfile.ZipFile(source) as zin, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            name = info.filename
            if name.startswith(("Basic/", "Scripts/")) or name.endswith("vbaProject.bin"):
                stripped_parts += 1
                continue
            data = zin.read(name)
            if name.endswith(".rels"):
                data = _strip_external_rels(data, name)
            zout.writestr(info.filename, data)
    if stripped_parts:
        log.warning("stripped %d macro/script parts from preview input %s", stripped_parts, source.name)
    target.chmod(0o600)
    return target


def _prepare_profile(profile: Path) -> None:
    # Issue #144: the throwaway profile starts with macro execution disabled;
    # even if a malicious part survived sanitization, Basic cannot run.
    user_dir = profile / "user"
    user_dir.mkdir(parents=True, exist_ok=True)
    xcu = user_dir / "registrymodifications.xcu"
    xcu.write_text(MACRO_DISABLE_XCU, encoding="utf-8")
    xcu.chmod(0o600)


def _soffice_command(binary: str, profile: Path, pptx_path: Path, out_dir: Path) -> list[str]:
    return [
        binary, "--headless", "--norestore", "--nolockcheck", "--nofirststartwizard",
        f"-env:UserInstallation=file://{profile}",
        "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx_path),
    ]


def _wrap_network_namespace(command: list[str]) -> list[str]:
    # Issue #144: on Linux, run soffice without network access via a user +
    # net namespace; probe once and fail soft to sanitization-only on hosts
    # without namespace support.
    global _unshare_usable
    if not sys.platform.startswith("linux"):
        return command
    if _unshare_usable is None:
        unshare = shutil.which("unshare")
        if not unshare:
            _unshare_usable = False
        else:
            try:
                probe = subprocess.run(
                    [unshare, "--user", "--map-root-user", "--net", "true"],
                    capture_output=True, timeout=10,
                )
                _unshare_usable = probe.returncode == 0
            except (OSError, subprocess.SubprocessError):
                _unshare_usable = False
            if not _unshare_usable:
                log.warning("network namespaces unavailable; relying on input sanitization for SSRF")
    if _unshare_usable:
        unshare = shutil.which("unshare")
        return [unshare, "--user", "--map-root-user", "--net", "--"] + command
    return command


def _run_sandboxed(command: list[str], timeout_s: float) -> subprocess.Popen:
    # Issue #144: every renderer child runs in its own process group so a
    # timeout kills soffice plus any helper it forked — no zombies left.
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
    )
    try:
        process.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired as error:
        log.error("renderer timed out after %ss: %s", timeout_s, command[0])
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            log.error("renderer group %d did not die after SIGKILL", process.pid)
        raise RenderPoolUnavailableError("LibreOffice conversion timed out", pgid=process.pid) from error
    if process.returncode != 0:
        stderr_tail = (process.stderr.read()[-400:] if process.stderr else b"").decode(errors="replace")
        log.error("renderer failed rc=%s: %s", process.returncode, stderr_tail)
        raise RenderPoolUnavailableError("LibreOffice conversion failed")
    return process


async def render_pages(pptx_path: Path, out_dir: Path, dpi: int) -> list[Path]:
    binary = soffice_binary()
    if not binary:
        raise RenderPoolUnavailableError(
            "no LibreOffice binary on this host; PNG previews unavailable")
    if dpi not in ALLOWED_DPI:
        raise ValueError(f"dpi must be one of {sorted(ALLOWED_DPI)}, got {dpi}")
    async with _pool:
        return await asyncio.to_thread(
            _convert_blocking, binary, pptx_path, out_dir, dpi)


def _convert_blocking(binary: str, pptx_path: Path, out_dir: Path, dpi: int, memory_wait_s: float | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    timeout_s = _render_timeout()
    wait_s = timeout_s if memory_wait_s is None else memory_wait_s
    if not _await_memory_floor(wait_s):
        raise RenderPoolUnavailableError(
            f"memory below {MEMORY_FLOOR_BYTES} bytes for {wait_s:.0f}s; render queued out")
    profile = Path(tempfile.mkdtemp(prefix=PROFILE_PREFIX))
    try:
        _prepare_profile(profile)
        sanitized = _sanitize_pptx(pptx_path, profile / "input")
        command = _soffice_command(binary, profile, sanitized, out_dir)
        _run_sandboxed(_wrap_network_namespace(command), timeout_s)
        pdf_path = out_dir / (pptx_path.stem + ".pdf")
        if not pdf_path.is_file():
            raise RenderPoolUnavailableError("LibreOffice produced no pdf")
        pdftoppm = shutil.which("pdftoppm")
        if not pdftoppm:
            raise RenderPoolUnavailableError(
                "no pdftoppm on this host; PNG previews unavailable")
        _run_sandboxed(
            [pdftoppm, "-png", "-r", str(dpi), str(pdf_path), str(out_dir / pptx_path.stem)],
            timeout_s,
        )
        pages = sorted(out_dir.glob(pptx_path.stem + "-*.png"))
        log.info("rendered %d preview pages at %d dpi", len(pages), dpi)
        return pages
    except subprocess.CalledProcessError as error:
        log.error("preview conversion failed: %s", error)
        raise RenderPoolUnavailableError("LibreOffice conversion failed") from error
    finally:
        shutil.rmtree(profile, ignore_errors=True)

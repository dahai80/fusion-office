# Preview renderer (spec render_preview): LibreOffice headless -> pdf ->
# png per page, cached by (revision, slide content hash, dpi). The pool is
# absent on hosts without soffice and the route must say so with 503.
# Pool: asyncio.Semaphore(2), 60s default cap, throwaway profile dir per call.
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

log = logging.getLogger("office_api.deck_preview")

RENDER_TIMEOUT_S = int(os.environ.get("FUSION_OFFICE_API_RENDER_TIMEOUT_S", "60"))
MAX_WORKERS = 2
MAX_DPI = 200
ALLOWED_DPI = {96, 150, 200}
PROFILE_PREFIX = "fusion_lo_profile_"

_pool = asyncio.Semaphore(MAX_WORKERS)


def _render_timeout() -> int:
    return int(os.environ.get("FUSION_OFFICE_API_RENDER_TIMEOUT_S", str(RENDER_TIMEOUT_S)))


class RenderPoolUnavailableError(Exception):
    pass


def soffice_binary() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    if sys.platform == "darwin":
        app_path = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        if Path(app_path).is_file():
            return app_path
    return None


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


def _convert_blocking(binary: str, pptx_path: Path, out_dir: Path, dpi: int) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix=PROFILE_PREFIX))
    timeout_s = _render_timeout()
    try:
        subprocess.run(
            [binary, "--headless", f"-env:UserInstallation=file://{profile}",
             "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx_path)],
            check=True, timeout=timeout_s, capture_output=True,
        )
        pdf_path = out_dir / (pptx_path.stem + ".pdf")
        if not pdf_path.is_file():
            raise RenderPoolUnavailableError("LibreOffice produced no pdf")
        pdftoppm = shutil.which("pdftoppm")
        if not pdftoppm:
            raise RenderPoolUnavailableError(
                "no pdftoppm on this host; PNG previews unavailable")
        subprocess.run(
            [pdftoppm, "-png", "-r", str(dpi), str(pdf_path), str(out_dir / pptx_path.stem)],
            check=True, timeout=timeout_s, capture_output=True,
        )
        pages = sorted(out_dir.glob(pptx_path.stem + "-*.png"))
        log.info("rendered %d preview pages at %d dpi", len(pages), dpi)
        return pages
    except subprocess.CalledProcessError as error:
        log.error("preview conversion failed: %s", error.stderr[-400:] if error.stderr else error)
        raise RenderPoolUnavailableError("LibreOffice conversion failed") from error
    except subprocess.TimeoutExpired as error:
        log.error("preview conversion timed out after %ds", timeout_s)
        raise RenderPoolUnavailableError("LibreOffice conversion timed out") from error
    finally:
        shutil.rmtree(profile, ignore_errors=True)

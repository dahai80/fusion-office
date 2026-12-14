# Preview renderer (spec render_preview): LibreOffice headless -> pdf ->
# png per page, cached by (revision, slide content hash, dpi). The pool is
# absent on hosts without soffice and the route must say so with 503.
from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

log = logging.getLogger("office_api.deck_preview")

RENDER_TIMEOUT_S = 30
MAX_DPI = 200


class RenderPoolUnavailableError(Exception):
    pass


def soffice_binary() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def render_pages(pptx_path: Path, out_dir: Path, dpi: int) -> list[Path]:
    binary = soffice_binary()
    if not binary:
        raise RenderPoolUnavailableError("no LibreOffice binary on this host; PNG previews unavailable")
    dpi = min(dpi, MAX_DPI)
    out_dir.mkdir(parents=True, exist_ok=True)
    profile = out_dir / ".lo-profile"
    subprocess.run(
        [binary, "--headless", f"-env:UserInstallation=file://{profile}",
         "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx_path)],
        check=True, timeout=RENDER_TIMEOUT_S, capture_output=True,
    )
    pdf_path = out_dir / (pptx_path.stem + ".pdf")
    if not pdf_path.is_file():
        raise RenderPoolUnavailableError("LibreOffice produced no pdf")
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        raise RenderPoolUnavailableError("no pdftoppm on this host; PNG previews unavailable")
    subprocess.run(
        [pdftoppm, "-png", "-r", str(dpi), str(pdf_path), str(out_dir / pptx_path.stem)],
        check=True, timeout=RENDER_TIMEOUT_S, capture_output=True,
    )
    pages = sorted(out_dir.glob(pptx_path.stem + "-*.png"))
    log.info("rendered %d preview pages at %d dpi", len(pages), dpi)
    return pages

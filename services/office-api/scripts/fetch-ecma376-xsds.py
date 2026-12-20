# Issue #145: fetch the ECMA-376 Part 4 (5th edition) package and lay out
# the transitional XSDs for the pptx compliance gate. The Part 4 zip wraps
# OfficeOpenXML-XMLSchema-Transitional.zip, whose 26 XSD files sit flat and
# cross-reference each other by bare file name. Idempotent: a verified
# download and a marker file short-circuit later runs (CI caches the
# runner directory).
from __future__ import annotations

import argparse
import io
import logging
import shutil
import sys
import time
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("fetch-ecma376-xsds")

URL = "https://ecma-international.org/wp-content/uploads/ECMA-376-4_5th_edition_december_2016.zip"
INNER_NAME = "OfficeOpenXML-XMLSchema-Transitional.zip"
CACHE_DIR = Path.home() / ".cache" / "fusion-office" / "ecma376-xsd"
ZIP_PATH = CACHE_DIR / "part4.zip"
EXTRACT_DIR = CACHE_DIR / "xsd"
MARKER = EXTRACT_DIR / ".ready"
ANCHOR_NAME = "pml.xsd"
DOWNLOAD_TIMEOUT_S = 600
RESUME_ROUNDS = 40


def _remote_size() -> int | None:
    try:
        request = Request(URL, method="HEAD")
        with urlopen(request, timeout=60) as response:
            length = response.headers.get("Content-Length")
            return int(length) if length else None
    except OSError as error:
        log.warning("HEAD request failed: %s", error)
        return None


def _verify_zip() -> bool:
    try:
        with zipfile.ZipFile(ZIP_PATH) as bundle:
            if bundle.testzip() is not None:
                return False
            return INNER_NAME in bundle.namelist()
    except (OSError, zipfile.BadZipFile) as error:
        log.info("zip not usable yet: %s", error)
        return False


def download() -> None:
    if _verify_zip():
        log.info("existing zip verified")
        return
    expected = _remote_size()
    for round_index in range(RESUME_ROUNDS):
        offset = ZIP_PATH.stat().st_size if ZIP_PATH.exists() else 0
        # 416 means the server has no bytes past our offset: the file is
        # fully sized, so only the integrity check can still rescue it.
        if offset and offset == expected:
            log.warning("offset %d already equals remote size", offset)
            return
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        log.info("download round %d from byte %d", round_index + 1, offset)
        try:
            request = Request(URL, headers=headers)
            with (
                urlopen(request, timeout=DOWNLOAD_TIMEOUT_S) as response,
                ZIP_PATH.open("ab") as sink,
            ):
                shutil.copyfileobj(response, sink, length=1 << 20)
        except OSError as error:
            log.warning("download interrupted: %s", error)
        if _verify_zip():
            return
        time.sleep(2)
    raise SystemExit("download did not complete after resume rounds; rerun the script")


def extract() -> Path:
    if MARKER.exists() and (EXTRACT_DIR / ANCHOR_NAME).is_file():
        return EXTRACT_DIR
    log.info("extracting %s", INNER_NAME)
    shutil.rmtree(EXTRACT_DIR, ignore_errors=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH) as bundle:
        inner_bytes = bundle.read(INNER_NAME)
    count = 0
    with zipfile.ZipFile(io.BytesIO(inner_bytes)) as schemas:
        for info in schemas.infolist():
            name = info.filename
            if info.is_dir() or not name.lower().endswith(".xsd"):
                continue
            if name != Path(name).name:
                log.warning("skipping nested zip entry: %s", name)
                continue
            (EXTRACT_DIR / name).write_bytes(schemas.read(info))
            count += 1
    log.info("extracted %d XSD files", count)
    if not (EXTRACT_DIR / ANCHOR_NAME).is_file():
        raise SystemExit(f"no {ANCHOR_NAME} in {INNER_NAME}")
    MARKER.touch()
    return EXTRACT_DIR


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch ECMA-376 transitional XSD bundle for the pptx compliance gate"
    )
    parser.parse_args()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    download()
    xsd_path = extract()
    print(xsd_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Turn uploaded PDF / JPG / PNG files into safe page images.

Every file is checked by its first bytes (not its name or declared type), decoded, and
re-encoded as a plain JPEG. The original upload is never stored or served, which also
strips any hidden data (scripts, metadata, embedded files) inside it.
"""
import io
import shutil
import warnings
from pathlib import Path

import pypdfium2 as pdfium
from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from .config import settings

PDF, PNG, JPG = "pdf", "png", "jpg"


def sniff(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return PDF
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data.startswith(b"\xff\xd8\xff"):
        return JPG
    return None


def _jpeg(img: Image.Image) -> bytes:
    img = img.convert("RGB")
    if img.width > settings.page_width_px:
        h = round(img.height * settings.page_width_px / img.width)
        img = img.resize((settings.page_width_px, h), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88, optimize=True)
    return out.getvalue()


def _from_image(data: bytes, name: str) -> list[bytes]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # decompression-bomb warnings become errors
            img = Image.open(io.BytesIO(data))
            if img.width * img.height > settings.max_image_pixels:
                raise HTTPException(422, f"{name}: image is too large (over {settings.max_image_pixels // 1_000_000} megapixels)")
            img.load()
            return [_jpeg(img)]
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(422, f"{name}: this image could not be read")


def _from_pdf(data: bytes, name: str, room: int) -> list[bytes]:
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception:
        raise HTTPException(422, f"{name}: this PDF could not be opened (it may be damaged or password protected)")
    try:
        if len(pdf) == 0:
            raise HTTPException(422, f"{name}: the PDF has no pages")
        if len(pdf) > room:
            raise HTTPException(422, f"{name}: too many pages (the paper can have {settings.max_pages} pages in total)")
        pages = []
        for i in range(len(pdf)):
            page = pdf[i]
            width_pts = max(page.get_width(), 1)
            scale = min(max(settings.page_width_px / width_pts, 0.5), 4)
            pages.append(_jpeg(page.render(scale=scale).to_pil()))
        return pages
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, f"{name}: this PDF could not be read")
    finally:
        pdf.close()


def process_uploads(files: list[tuple[str, bytes]]) -> list[bytes]:
    """files: (display name, bytes). Returns JPEG bytes, one per page, in order."""
    if not files:
        raise HTTPException(422, "Choose at least one file")
    if len(files) > settings.max_upload_files:
        raise HTTPException(422, f"Too many files (maximum {settings.max_upload_files})")
    pages: list[bytes] = []
    for name, data in files:
        kind = sniff(data)
        if kind is None:
            raise HTTPException(422, f"{name}: only PDF, JPG and PNG files are accepted")
        room = settings.max_pages - len(pages)
        got = _from_pdf(data, name, room) if kind == PDF else _from_image(data, name)
        if len(pages) + len(got) > settings.max_pages:
            raise HTTPException(422, f"Too many pages (maximum {settings.max_pages})")
        pages += got
    return pages


def paper_dir(paper_id: int) -> Path:
    return Path(settings.upload_dir) / "papers" / str(int(paper_id))


def save_pages(paper_id: int, pages: list[bytes]) -> None:
    d = paper_dir(paper_id)
    d.mkdir(parents=True, exist_ok=True)
    for n, data in enumerate(pages, start=1):
        (d / f"{n}.jpg").write_bytes(data)


def remove_pages(paper_id: int) -> None:
    shutil.rmtree(paper_dir(paper_id), ignore_errors=True)


def page_path(paper_id: int, n: int) -> Path:
    return paper_dir(paper_id) / f"{int(n)}.jpg"

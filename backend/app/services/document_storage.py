"""Private document storage and strict upload validation for CarbonKhata.

Security guarantees:
- Files are stored privately under settings.private_storage_dir using server-generated
  UUID filenames ({uuid}.{ext}). User filenames are never used on disk.
- Strict byte size, magic-byte, declared MIME, PDF page count, encryption, and image
  pixel dimension limits reject executables, HTML, SVG, archives, bombs, and corrupt files.
- Retrieval and deletion strictly enforce path containment via resolve().relative_to().
- Scanned PDF page rendering via pypdfium2 is bounded to max 5 pages / 1600px max dimension.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
import uuid
import warnings
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from ..config import get_settings

MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MiB
MAX_PDF_PAGES = 20
MAX_IMAGE_DIMENSION = 8000
MAX_IMAGE_PIXELS = 40_000_000  # 40 MP decompression-bomb guard
MAX_RENDER_PAGES = 5
MAX_RENDER_DIMENSION = 1600
DEFAULT_RENDER_DPI = 150
DEFAULT_RETENTION_DAYS = 365

_SAFE_STORAGE_KEY_RE = re.compile(
    r"^[0-9a-f]{32}\.(pdf|png|jpg|txt|csv)$", re.IGNORECASE
)
_BLOCKED_EXTENSIONS = frozenset(
    {
        ".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".msi", ".scr", ".com", ".vbs",
        ".js", ".mjs", ".jar", ".class", ".py", ".php", ".rb",
        ".html", ".htm", ".xhtml", ".svg", ".svgz", ".xml",
        ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".rar", ".7z", ".docx", ".xlsx", ".pptx",
    }
)
_EXECUTABLE_OR_ARCHIVE_MAGIC = (
    b"MZ",                      # PE/EXE/DLL
    b"\x7fELF",                 # ELF binary
    b"\xfe\xed\xfa\xce",        # Mach-O 32
    b"\xfe\xed\xfa\xcf",        # Mach-O 64
    b"\xcf\xfa\xed\xfe",        # Mach-O 64 LE
    b"\xca\xfe\xba\xbe",        # Mach-O fat / Java class
    b"PK\x03\x04",              # ZIP / Office XML / JAR
    b"PK\x05\x06",              # Empty ZIP
    b"\x1f\x8b",                # GZIP
    b"Rar!\x1a\x07",            # RAR
    b"7z\xbc\xaf\x27\x1c",      # 7-Zip
    b"BZh",                     # BZIP2
    b"\xfd7zXZ\x00",            # XZ
    b"#!",                      # Shell/script shebang
)
_PDF_MAGIC = b"%PDF-"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"

_HTML_OR_SVG_TEXT_RE = re.compile(
    r"(?is)^\s*(?:<\?xml[^>]*\?>\s*)?(?:<!doctype\s+html|<html\b|<head\b|<body\b|<script\b|<iframe\b|<svg\b)"
)
_INLINE_DANGEROUS_MARKUP_RE = re.compile(r"(?is)<(?:script|svg|iframe|object|embed)\b")
_DECLARED_MIME_ALLOWLIST = {
    "pdf": frozenset({"application/pdf", "application/x-pdf", "", "application/octet-stream"}),
    "png": frozenset({"image/png", "", "application/octet-stream"}),
    "jpg": frozenset({"image/jpeg", "image/jpg", "image/pjpeg", "", "application/octet-stream"}),
    "txt": frozenset({"text/plain", "", "application/octet-stream"}),
    "csv": frozenset(
        {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel", "", "application/octet-stream"}
    ),
}
_CANONICAL_MIME = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "txt": "text/plain",
    "csv": "text/csv",
}


# ---------------------------------------------------------------------------
# Typed storage errors
# ---------------------------------------------------------------------------


class DocumentStorageError(Exception):
    """Base typed error for document validation, storage, and rendering failures."""

    code: str = "document_storage_error"
    http_status: int = 400

    def __init__(self, message: str, *, code: Optional[str] = None, http_status: Optional[int] = None):
        super().__init__(message)
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status


class EmptyDocumentError(DocumentStorageError):
    code = "empty_document"
    http_status = 400


class DocumentTooLargeError(DocumentStorageError):
    code = "file_too_large"
    http_status = 413


class UnsupportedDocumentTypeError(DocumentStorageError):
    code = "unsupported_file_type"
    http_status = 415


class EncryptedDocumentError(DocumentStorageError):
    code = "encrypted_pdf"
    http_status = 422


class CorruptedDocumentError(DocumentStorageError):
    code = "corrupted_document"
    http_status = 422


class DocumentLimitError(DocumentStorageError):
    code = "document_limit_exceeded"
    http_status = 422


class DocumentNotFoundError(DocumentStorageError):
    code = "document_not_found"
    http_status = 404


class UnsafePathError(DocumentStorageError):
    code = "unsafe_storage_path"
    http_status = 400


class PdfRenderUnavailableError(DocumentStorageError):
    code = "pdf_render_unavailable"
    http_status = 503


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ValidatedDocument:
    ext: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    display_filename: str
    page_count: Optional[int] = None
    width_px: Optional[int] = None
    height_px: Optional[int] = None


@dataclass(frozen=True)
class StoredDocument:
    storage_key: str
    storage_path: Path
    ext: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    display_filename: str
    page_count: Optional[int] = None
    width_px: Optional[int] = None
    height_px: Optional[int] = None


@dataclass(frozen=True)
class RetentionStatus:
    retention_days: int
    age_days: int
    expires_at: datetime
    is_expired: bool


# ---------------------------------------------------------------------------
# Path and filename helpers
# ---------------------------------------------------------------------------


def _get_base_dir(base_dir: Optional[Path] = None) -> Path:
    target = Path(base_dir) if base_dir is not None else Path(get_settings().private_storage_dir)
    resolved = target.resolve()
    parts_lower = [p.lower() for p in resolved.parts]
    if "frontend" in parts_lower and "public" in parts_lower:
        raise UnsafePathError("Private document storage must not reside inside frontend/public.")
    return resolved


def sanitize_display_filename(original_filename: Optional[str]) -> str:
    """Sanitize original filename strictly for display metadata (never used on disk)."""
    name = (original_filename or "document").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]+", "", name).strip()
    if not name or name in (".", ".."):
        return "document"
    return name[:180]


def resolve_safe_storage_path(storage_key: str, base_dir: Optional[Path] = None) -> Path:
    """Validate UUID storage key and verify strict containment inside private storage."""
    if not storage_key or "\x00" in storage_key:
        raise UnsafePathError("Invalid document storage key.")
    if not _SAFE_STORAGE_KEY_RE.match(storage_key):
        raise UnsafePathError("Document storage key format is not permitted.")

    base = _get_base_dir(base_dir)
    candidate = (base / storage_key).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise UnsafePathError("Resolved document path escapes private storage directory.") from exc
    return candidate


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _check_pdf(content_bytes: bytes) -> int:
    try:
        import pypdf
        from pypdf.errors import PdfReadError
    except ImportError as exc:
        raise CorruptedDocumentError("PDF validation library is unavailable.") from exc

    try:
        reader = pypdf.PdfReader(io.BytesIO(content_bytes), strict=False)
    except PdfReadError as exc:
        raise CorruptedDocumentError("PDF file is corrupted or unreadable.") from exc
    except Exception as exc:
        raise CorruptedDocumentError("PDF file could not be parsed safely.") from exc

    if getattr(reader, "is_encrypted", False):
        raise EncryptedDocumentError("Encrypted or password-protected PDFs are not supported.")

    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise CorruptedDocumentError("PDF page structure is corrupted or unreadable.") from exc

    if page_count <= 0:
        raise CorruptedDocumentError("PDF contains no readable pages.")
    if page_count > MAX_PDF_PAGES:
        raise DocumentLimitError(
            f"PDF has {page_count} pages; maximum allowed is {MAX_PDF_PAGES} pages."
        )
    return page_count


def _check_image(content_bytes: bytes, expected_ext: str) -> Tuple[int, int]:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise CorruptedDocumentError("Image validation library is unavailable.") from exc

    expected_format = "PNG" if expected_ext == "png" else "JPEG"
    previous_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content_bytes)) as img:
                if (img.format or "").upper() != expected_format:
                    raise UnsupportedDocumentTypeError(
                        "Image file contents do not match the expected format."
                    )
                width, height = img.size
                if width <= 0 or height <= 0:
                    raise CorruptedDocumentError("Image dimensions are invalid.")
                if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                    raise DocumentLimitError(
                        f"Image dimensions ({width}x{height}) exceed max {MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION} px."
                    )
                if width * height > MAX_IMAGE_PIXELS:
                    raise DocumentLimitError(
                        f"Image pixel count exceeds max {MAX_IMAGE_PIXELS:,} pixels."
                    )
                img.verify()
                return int(width), int(height)
    except DocumentStorageError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise DocumentLimitError("Image exceeds safe decompression limits.") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise CorruptedDocumentError("Image file is corrupted or unreadable.") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = previous_limit


def _check_utf8_text(content_bytes: bytes) -> str:
    if b"\x00" in content_bytes:
        raise UnsupportedDocumentTypeError("Binary bytes are not permitted in text or CSV uploads.")
    try:
        decoded = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnsupportedDocumentTypeError("Text and CSV uploads must be valid UTF-8.") from exc
    if not decoded.strip():
        raise EmptyDocumentError("Uploaded text or CSV file contains no readable content.")
    head = decoded[:4096]
    if _HTML_OR_SVG_TEXT_RE.search(head) or _INLINE_DANGEROUS_MARKUP_RE.search(head):
        raise UnsupportedDocumentTypeError("HTML, SVG, and embedded script content are rejected.")
    return decoded


def validate_document_upload(
    content_bytes: bytes,
    *,
    original_filename: Optional[str] = None,
    declared_mime: Optional[str] = None,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> ValidatedDocument:
    """Validate uploaded document strictly by size, extension, declared MIME, and magic bytes."""
    if not content_bytes:
        raise EmptyDocumentError("Uploaded file is empty.")
    if len(content_bytes) > max_bytes:
        raise DocumentTooLargeError(
            f"Uploaded file exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MiB."
        )

    display_name = sanitize_display_filename(original_filename)
    ext_from_name = Path(display_name).suffix.lower()
    if ext_from_name in _BLOCKED_EXTENSIONS:
        raise UnsupportedDocumentTypeError(
            f"File extension '{ext_from_name}' is not permitted."
        )

    mime_clean = (declared_mime or "").split(";", 1)[0].strip().lower()
    if mime_clean in (
        "text/html",
        "application/xhtml+xml",
        "image/svg+xml",
        "application/javascript",
        "text/javascript",
        "application/zip",
        "application/x-zip-compressed",
        "application/x-msdownload",
        "application/x-executable",
        "application/gzip",
        "application/x-rar-compressed",
        "application/x-7z-compressed",
    ):
        raise UnsupportedDocumentTypeError(f"Declared MIME type '{mime_clean}' is not permitted.")

    for sig in _EXECUTABLE_OR_ARCHIVE_MAGIC:
        if content_bytes.startswith(sig):
            raise UnsupportedDocumentTypeError("Executables, scripts, and archives are rejected.")

    sha256_hex = hashlib.sha256(content_bytes).hexdigest()
    page_count: Optional[int] = None
    width_px: Optional[int] = None
    height_px: Optional[int] = None

    if content_bytes.startswith(_PDF_MAGIC):
        detected_ext = "pdf"
        if mime_clean not in _DECLARED_MIME_ALLOWLIST["pdf"]:
            raise UnsupportedDocumentTypeError("Declared MIME type does not match PDF content.")
        page_count = _check_pdf(content_bytes)
    elif content_bytes.startswith(_PNG_MAGIC):
        detected_ext = "png"
        if mime_clean not in _DECLARED_MIME_ALLOWLIST["png"]:
            raise UnsupportedDocumentTypeError("Declared MIME type does not match PNG content.")
        width_px, height_px = _check_image(content_bytes, "png")
    elif content_bytes.startswith(_JPEG_MAGIC):
        detected_ext = "jpg"
        if mime_clean not in _DECLARED_MIME_ALLOWLIST["jpg"]:
            raise UnsupportedDocumentTypeError("Declared MIME type does not match JPEG content.")
        width_px, height_px = _check_image(content_bytes, "jpg")
    else:
        if ext_from_name not in (".txt", ".csv", "") and mime_clean not in (
            "text/plain",
            "text/csv",
            "application/csv",
            "application/vnd.ms-excel",
            "",
            "application/octet-stream",
        ):
            raise UnsupportedDocumentTypeError(
                "Unsupported document type. Upload PDF, PNG, JPEG, UTF-8 TXT, or UTF-8 CSV."
            )
        _check_utf8_text(content_bytes)
        if ext_from_name == ".csv" or mime_clean in ("text/csv", "application/csv", "application/vnd.ms-excel"):
            detected_ext = "csv"
        elif ext_from_name in (".txt", "") and mime_clean in _DECLARED_MIME_ALLOWLIST["txt"]:
            detected_ext = "txt"
        else:
            raise UnsupportedDocumentTypeError(
                "Unsupported document type. Upload PDF, PNG, JPEG, UTF-8 TXT, or UTF-8 CSV."
            )

    return ValidatedDocument(
        ext=detected_ext,
        mime_type=_CANONICAL_MIME[detected_ext],
        file_size_bytes=len(content_bytes),
        sha256=sha256_hex,
        display_filename=display_name,
        page_count=page_count,
        width_px=width_px,
        height_px=height_px,
    )


# ---------------------------------------------------------------------------
# PDF text extraction and bounded scanned-page rendering
# ---------------------------------------------------------------------------


def extract_pdf_text_pages(content_bytes: bytes) -> List[Tuple[int, str]]:
    """Extract 1-indexed (page_number, text) pairs from a validated non-encrypted PDF."""
    _check_pdf(content_bytes)
    import pypdf

    try:
        reader = pypdf.PdfReader(io.BytesIO(content_bytes), strict=False)
        pages: List[Tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append((idx, text))
        return pages
    except DocumentStorageError:
        raise
    except Exception as exc:
        raise CorruptedDocumentError("Failed to extract text from PDF.") from exc


def render_pdf_pages(
    content_bytes: bytes,
    *,
    max_pages: int = MAX_RENDER_PAGES,
    max_dimension: int = MAX_RENDER_DIMENSION,
    base_dpi: int = DEFAULT_RENDER_DPI,
) -> List[bytes]:
    """Render up to max_pages (capped at 5) of a PDF to bounded PNG byte buffers."""
    page_count = _check_pdf(content_bytes)
    capped_pages = max(1, min(page_count, max_pages, MAX_RENDER_PAGES))
    capped_dim = max(256, min(max_dimension, MAX_RENDER_DIMENSION))

    try:
        import pypdfium2 as pdfium
        from PIL import Image
    except ImportError as exc:
        raise PdfRenderUnavailableError(
            "Scanned PDF rendering requires pypdfium2 and Pillow."
        ) from exc

    pdf_doc = None
    rendered_pngs: List[bytes] = []
    try:
        pdf_doc = pdfium.PdfDocument(content_bytes)
        for page_index in range(capped_pages):
            page = None
            bitmap = None
            try:
                page = pdf_doc[page_index]
                width_pt, height_pt = page.get_size()
                max_pt = max(float(width_pt), float(height_pt), 1.0)
                dpi_scale = float(base_dpi) / 72.0
                dim_scale = float(capped_dim) / max_pt
                scale = min(dpi_scale, dim_scale)
                if scale <= 0:
                    scale = 1.0
                bitmap = page.render(scale=scale)
                pil_img = bitmap.to_pil()
                try:
                    if max(pil_img.size) > capped_dim:
                        pil_img.thumbnail((capped_dim, capped_dim), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    pil_img.convert("RGB").save(buf, format="PNG", optimize=True)
                    rendered_pngs.append(buf.getvalue())
                finally:
                    pil_img.close()
            finally:
                if bitmap is not None and hasattr(bitmap, "close"):
                    bitmap.close()
                if page is not None and hasattr(page, "close"):
                    page.close()
    except DocumentStorageError:
        raise
    except Exception as exc:
        raise PdfRenderUnavailableError(
            "Unable to render scanned PDF pages for review or extraction."
        ) from exc
    finally:
        if pdf_doc is not None and hasattr(pdf_doc, "close"):
            pdf_doc.close()

    return rendered_pngs


# ---------------------------------------------------------------------------
# Private storage CRUD + retention helper
# ---------------------------------------------------------------------------


def store_document(
    content_bytes: bytes,
    *,
    original_filename: Optional[str] = None,
    declared_mime: Optional[str] = None,
    base_dir: Optional[Path] = None,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> StoredDocument:
    """Validate and atomically persist an uploaded document under a UUID filename."""
    validated = validate_document_upload(
        content_bytes,
        original_filename=original_filename,
        declared_mime=declared_mime,
        max_bytes=max_bytes,
    )
    base = _get_base_dir(base_dir)
    base.mkdir(parents=True, exist_ok=True)

    storage_key = f"{uuid.uuid4().hex}.{validated.ext}"
    dest = resolve_safe_storage_path(storage_key, base_dir=base)

    fd, tmp_name = tempfile.mkstemp(prefix=".ck_upload_", dir=str(base))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(dest))
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise

    return StoredDocument(
        storage_key=storage_key,
        storage_path=dest,
        ext=validated.ext,
        mime_type=validated.mime_type,
        file_size_bytes=validated.file_size_bytes,
        sha256=validated.sha256,
        display_filename=validated.display_filename,
        page_count=validated.page_count,
        width_px=validated.width_px,
        height_px=validated.height_px,
    )


def get_document_path(storage_key: str, *, base_dir: Optional[Path] = None) -> Path:
    """Return validated filesystem path for a stored document, raising 404 if missing."""
    path = resolve_safe_storage_path(storage_key, base_dir=base_dir)
    if not path.is_file():
        raise DocumentNotFoundError("Stored document file was not found.")
    return path


def read_document_bytes(storage_key: str, *, base_dir: Optional[Path] = None) -> bytes:
    """Safely read stored document bytes after path-containment verification."""
    return get_document_path(storage_key, base_dir=base_dir).read_bytes()


def delete_document(storage_key: str, *, base_dir: Optional[Path] = None) -> bool:
    """Delete a privately stored document from disk. Returns False if already absent."""
    path = resolve_safe_storage_path(storage_key, base_dir=base_dir)
    if not path.exists():
        return False
    path.unlink()
    return True


def check_retention(
    created_at: datetime,
    *,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    now: Optional[datetime] = None,
) -> RetentionStatus:
    """Evaluate document retention status from creation timestamp."""
    if created_at.tzinfo is None:
        created_utc = created_at.replace(tzinfo=timezone.utc)
    else:
        created_utc = created_at.astimezone(timezone.utc)
    current = (
        now.replace(tzinfo=timezone.utc)
        if (now is not None and now.tzinfo is None)
        else (now.astimezone(timezone.utc) if now is not None else datetime.now(timezone.utc))
    )
    expires_at = created_utc + timedelta(days=max(1, retention_days))
    age_days = max(0, (current - created_utc).days)
    return RetentionStatus(
        retention_days=max(1, retention_days),
        age_days=age_days,
        expires_at=expires_at,
        is_expired=current >= expires_at,
    )

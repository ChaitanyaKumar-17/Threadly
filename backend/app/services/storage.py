"""Local image storage, magic-byte MIME sniffing, size validation, and EXIF stripping."""

import io
import uuid
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageOps, ImageSequence

from app.config import get_settings

ALLOWED_MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
}

MAX_IMAGES_PER_POST = 9


class ImageValidationError(ValueError):
    """Raised when an uploaded image fails MIME, format, or size validation."""


def sniff_image_mime(raw_bytes: bytes) -> str:
    """Detect image MIME type strictly from file header magic bytes + Pillow decode."""
    if len(raw_bytes) < 12:
        raise ImageValidationError("File is too small to be a valid image.")

    if raw_bytes.startswith(b"\xff\xd8\xff"):
        detected = "image/jpeg"
    elif raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = "image/png"
    elif raw_bytes.startswith((b"GIF87a", b"GIF89a")):
        detected = "image/gif"
    else:
        raise ImageValidationError(
            "Unsupported file type. Only JPEG, PNG, and GIF images are allowed."
        )

    try:
        with PILImage.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
    except Exception as exc:
        raise ImageValidationError("Corrupted or invalid image file.") from exc

    return detected


def strip_exif_and_reencode(raw_bytes: bytes, mime_type: str) -> bytes:
    """Strip all EXIF/metadata from JPEG, PNG, or GIF bytes while preserving orientation."""
    out = io.BytesIO()
    with PILImage.open(io.BytesIO(raw_bytes)) as img:
        if mime_type == "image/jpeg":
            oriented = ImageOps.exif_transpose(img)
            if oriented.mode not in ("RGB", "L"):
                oriented = oriented.convert("RGB")
            clean = PILImage.new(oriented.mode, oriented.size)
            pixels = (
                list(oriented.get_flattened_data())
                if hasattr(oriented, "get_flattened_data")
                else list(oriented.getdata())
            )
            clean.putdata(pixels)
            clean.save(out, format="JPEG", quality=92)
        elif mime_type == "image/png":
            clean = img.copy()
            clean.info.clear()
            clean.save(out, format="PNG")
        elif mime_type == "image/gif":
            if getattr(img, "is_animated", False):
                frames = [frame.copy() for frame in ImageSequence.Iterator(img)]
                for f in frames:
                    f.info.pop("comment", None)
                duration = img.info.get("duration", 100)
                loop = img.info.get("loop", 0)
                frames[0].save(
                    out,
                    format="GIF",
                    save_all=True,
                    append_images=frames[1:],
                    duration=duration,
                    loop=loop,
                )
            else:
                clean = img.copy()
                clean.info.clear()
                clean.save(out, format="GIF")
        else:
            raise ImageValidationError(f"Unsupported MIME type: {mime_type}")

    return out.getvalue()


def store_uploaded_image(
    raw_bytes: bytes,
    *,
    post_id: int | None,
    thread_id: int,
) -> tuple[str, Path, str, int]:
    """Validate, strip EXIF, and store an uploaded image under UPLOAD_DIR.

    Returns (server_filename, stored_path, mime_type, size_bytes).
    """
    settings = get_settings()
    max_bytes = settings.MAX_IMAGE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise ImageValidationError(
            f"Image exceeds maximum allowed size of {settings.MAX_IMAGE_MB} MB."
        )

    mime_type = sniff_image_mime(raw_bytes)
    cleaned_bytes = strip_exif_and_reencode(raw_bytes, mime_type)

    if len(cleaned_bytes) > max_bytes:
        raise ImageValidationError(
            f"Processed image exceeds maximum allowed size of {settings.MAX_IMAGE_MB} MB."
        )

    ext = ALLOWED_MIME_TO_EXT[mime_type]
    server_filename = f"{uuid.uuid4().hex}.{ext}"
    subdir = str(post_id) if post_id is not None else f"thread_{thread_id}"

    upload_root = settings.resolved_upload_dir.resolve()
    target_dir = (upload_root / subdir).resolve()
    if not target_dir.is_relative_to(upload_root):
        raise ImageValidationError("Invalid upload target path.")
    target_dir.mkdir(parents=True, exist_ok=True)

    target_path = (target_dir / server_filename).resolve()
    if not target_path.is_relative_to(upload_root):
        raise ImageValidationError("Invalid upload file path.")

    target_path.write_bytes(cleaned_bytes)
    return server_filename, target_path, mime_type, len(cleaned_bytes)


def delete_stored_image_file(raw_path: str) -> None:
    """Safely delete an image file only if it resides under UPLOAD_DIR."""
    upload_root = get_settings().resolved_upload_dir.resolve()
    try:
        candidate = Path(raw_path).resolve()
        if candidate.is_relative_to(upload_root) and candidate.is_file():
            candidate.unlink()
    except OSError:
        pass

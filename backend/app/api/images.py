"""Image upload, metadata update, reordering, deletion, and file serving endpoints."""

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.threads import _get_thread_or_404
from app.config import get_settings
from app.db import get_db
from app.models import Image, Post, utcnow_iso
from app.schemas import ImageOut, ImageReorderRequest, ImageUpdate
from app.services.storage import (
    MAX_IMAGES_PER_POST,
    ImageValidationError,
    delete_stored_image_file,
    store_uploaded_image,
)

router = APIRouter(tags=["images"])


def serialize_image(image: Image) -> ImageOut:
    """Convert an Image ORM row into ImageOut."""
    return ImageOut(
        id=image.id,
        thread_id=image.thread_id,
        post_id=image.post_id,
        filename=image.filename,
        mime_type=image.mime_type,
        size_bytes=image.size_bytes,
        alt_text=image.alt_text,
        position=image.position,
        linkedin_image_urn=image.linkedin_image_urn,
        url=f"/api/images/{image.id}/file",
        created_at=image.created_at,
    )


async def _handle_upload(
    db: Session,
    *,
    thread_id: int,
    post_id: int | None,
    file: UploadFile,
    alt_text: str | None,
) -> ImageOut:
    """Validate count, read upload bytes, strip EXIF, save file, and insert DB row."""
    if post_id is not None:
        existing_count = (
            db.scalar(select(func.count(Image.id)).where(Image.post_id == post_id)) or 0
        )
    else:
        existing_count = (
            db.scalar(
                select(func.count(Image.id)).where(
                    Image.thread_id == thread_id, Image.post_id.is_(None)
                )
            )
            or 0
        )

    if existing_count >= MAX_IMAGES_PER_POST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum of {MAX_IMAGES_PER_POST} images allowed per post.",
        )

    raw_bytes = await file.read()
    try:
        server_filename, stored_path, mime_type, size_bytes = store_uploaded_image(
            raw_bytes,
            post_id=post_id,
            thread_id=thread_id,
        )
    except ImageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    row = Image(
        thread_id=thread_id,
        post_id=post_id,
        filename=server_filename,
        path=str(stored_path),
        mime_type=mime_type,
        size_bytes=size_bytes,
        alt_text=alt_text.strip() if alt_text and alt_text.strip() else None,
        position=existing_count,
        created_at=utcnow_iso(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_image(row)


@router.get("/threads/{thread_id}/images", response_model=list[ImageOut])
def list_thread_images(
    thread_id: int,
    unattached_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[ImageOut]:
    """List images in a thread (optionally only unattached composer images)."""
    _get_thread_or_404(db, thread_id)
    stmt = select(Image).where(Image.thread_id == thread_id)
    if unattached_only:
        stmt = stmt.where(Image.post_id.is_(None))
    stmt = stmt.order_by(Image.position.asc(), Image.id.asc())
    return [serialize_image(img) for img in db.scalars(stmt).all()]


@router.post(
    "/threads/{thread_id}/images",
    response_model=ImageOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_thread_image(
    thread_id: int,
    file: UploadFile = File(...),
    alt_text: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> ImageOut:
    """Upload from composer: attach to active review/drafting post or stage for next post."""
    _get_thread_or_404(db, thread_id)
    active_post = db.scalar(
        select(Post)
        .where(
            Post.thread_id == thread_id,
            Post.status.in_(("in_review", "drafting")),
        )
        .order_by(Post.id.desc())
        .limit(1)
    )
    return await _handle_upload(
        db,
        thread_id=thread_id,
        post_id=active_post.id if active_post is not None else None,
        file=file,
        alt_text=alt_text,
    )


@router.post(
    "/posts/{post_id}/images",
    response_model=ImageOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_post_image(
    post_id: int,
    file: UploadFile = File(...),
    alt_text: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> ImageOut:
    """Upload an image directly to a post."""
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    return await _handle_upload(
        db,
        thread_id=post.thread_id,
        post_id=post.id,
        file=file,
        alt_text=alt_text,
    )


@router.put("/posts/{post_id}/images/reorder", response_model=list[ImageOut])
def reorder_post_images(
    post_id: int,
    payload: ImageReorderRequest,
    db: Session = Depends(get_db),
) -> list[ImageOut]:
    """Reorder all images attached to a post."""
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    images = db.scalars(
        select(Image)
        .where(Image.post_id == post_id)
        .order_by(Image.position.asc(), Image.id.asc())
    ).all()
    by_id = {img.id: img for img in images}

    ordered: list[Image] = []
    seen: set[int] = set()
    for img_id in payload.image_ids:
        if img_id in by_id and img_id not in seen:
            ordered.append(by_id[img_id])
            seen.add(img_id)
    for img in images:
        if img.id not in seen:
            ordered.append(img)

    for idx, img in enumerate(ordered):
        img.position = idx
    db.commit()
    return [serialize_image(img) for img in ordered]


@router.patch("/images/{image_id}", response_model=ImageOut)
def update_image(
    image_id: int, payload: ImageUpdate, db: Session = Depends(get_db)
) -> ImageOut:
    """Update an image's alt text or position."""
    image = db.get(Image, image_id)
    if image is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    updates = payload.model_dump(exclude_unset=True)
    if "alt_text" in updates:
        raw_alt = updates["alt_text"]
        image.alt_text = raw_alt.strip() if isinstance(raw_alt, str) and raw_alt.strip() else None

    if "position" in updates and updates["position"] is not None:
        target_pos = max(0, int(updates["position"]))
        siblings = db.scalars(
            select(Image)
            .where(Image.thread_id == image.thread_id, Image.post_id == image.post_id)
            .order_by(Image.position.asc(), Image.id.asc())
        ).all()
        reordered = [img for img in siblings if img.id != image.id]
        insert_at = min(target_pos, len(reordered))
        reordered.insert(insert_at, image)
        for idx, img in enumerate(reordered):
            img.position = idx

    db.commit()
    db.refresh(image)
    return serialize_image(image)


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(image_id: int, db: Session = Depends(get_db)) -> None:
    """Delete an image record and its local file."""
    image = db.get(Image, image_id)
    if image is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    raw_path = image.path
    thread_id = image.thread_id
    post_id = image.post_id
    db.delete(image)
    db.flush()

    remaining = db.scalars(
        select(Image)
        .where(Image.thread_id == thread_id, Image.post_id == post_id)
        .order_by(Image.position.asc(), Image.id.asc())
    ).all()
    for idx, img in enumerate(remaining):
        img.position = idx

    db.commit()
    delete_stored_image_file(raw_path)


@router.get("/images/{image_id}/file")
def get_image_file(image_id: int, db: Session = Depends(get_db)) -> FileResponse:
    """Serve an uploaded image file safely."""
    image = db.get(Image, image_id)
    if image is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    upload_root = get_settings().resolved_upload_dir.resolve()
    file_path = Path(image.path).resolve()
    if not file_path.is_relative_to(upload_root) or not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image file missing")

    return FileResponse(
        path=file_path,
        media_type=image.mime_type,
        filename=image.filename,
    )

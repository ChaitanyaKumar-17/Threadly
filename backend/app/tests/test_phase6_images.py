"""Phase 6 tests: upload validation, EXIF stripping, 9-image limit, reorder, and composer staging."""

import io
import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image as PILImage

from app.tests.test_phase2_graph import _make_test_client


def _make_jpeg_with_exif() -> bytes:
    """Create a valid JPEG containing EXIF Make/Artist metadata."""
    img = PILImage.new("RGB", (64, 64), color=(22, 163, 74))
    exif = PILImage.Exif()
    exif[0x010F] = "TestCameraMaker"  # Make
    exif[0x013B] = "SecretPhotographer"  # Artist
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_png() -> bytes:
    """Create a valid small PNG."""
    img = PILImage.new("RGBA", (32, 32), color=(212, 175, 55, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_phase6_image_validation_exif_strip_limit_reorder_and_composer_attach(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify MIME sniffing, EXIF strip, 9-image limit, reorder, alt text, delete, and composer auto-attach."""
    upload_dir = tmp_path / "uploads"
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MAX_IMAGE_MB", "1")
    from app.config import get_settings

    get_settings.cache_clear()

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        lower = str(messages[0].content).lower()
        if "intent classifier" in lower:
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "Visual Storytelling",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "write a high-craft linkedin post" in lower:
            return (
                "Diagrams beat walls of text on LinkedIn.\n\n"
                "Pair one crisp visual with one sharp takeaway.\n\n"
                "What diagram style works best for you?\n\n"
                "#Design #Engineering #Content"
            )
        return "Visual Post"

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    app_db = tmp_path / "images.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with _make_test_client(app_db, checkpoint_db) as client:
        thread = client.post("/api/threads", json={"mode": "chat", "title": "Images Test"}).json()
        tid = thread["id"]

        # 1. Reject non-image disguised as .jpg (magic-byte sniffing)
        bad_res = client.post(
            f"/api/threads/{tid}/images",
            files={"file": ("malware.jpg", b"MZ\x90\x00not-an-image", "image/jpeg")},
        )
        assert bad_res.status_code == 400

        # 2. Reject oversized file (> 1 MB)
        oversize_res = client.post(
            f"/api/threads/{tid}/images",
            files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * (1024 * 1024 + 50), "image/png")},
        )
        assert oversize_res.status_code == 400

        # 3. Upload JPEG with EXIF from composer BEFORE any post exists (staged with post_id=None)
        jpeg_bytes = _make_jpeg_with_exif()
        with PILImage.open(io.BytesIO(jpeg_bytes)) as raw_check:
            assert len(raw_check.getexif()) > 0

        staged_res = client.post(
            f"/api/threads/{tid}/images",
            files={"file": ("photo.jpg", jpeg_bytes, "image/jpeg")},
            data={"alt_text": "Initial alt"},
        )
        assert staged_res.status_code == 201
        staged_img = staged_res.json()
        assert staged_img["post_id"] is None
        assert staged_img["alt_text"] == "Initial alt"

        # Verify EXIF metadata was stripped from served image
        file_res = client.get(staged_img["url"])
        assert file_res.status_code == 200
        with PILImage.open(io.BytesIO(file_res.content)) as clean_img:
            assert len(clean_img.getexif()) == 0

        # 4. Draft a new post -> staged composer image auto-attaches to the new post!
        draft_res = client.post(
            f"/api/threads/{tid}/messages",
            json={"content": "Write a post about visual storytelling"},
        )
        assert draft_res.status_code == 200
        state = client.get(f"/api/threads/{tid}/state").json()
        post_id = state["current_post"]["id"]
        assert len(state["current_post"]["images"]) == 1
        assert state["current_post"]["images"][0]["id"] == staged_img["id"]

        # 5. Composer upload while a post is in_review attaches directly to active post
        png_bytes = _make_png()
        second_res = client.post(
            f"/api/threads/{tid}/images",
            files={"file": ("chart.png", png_bytes, "image/png")},
        )
        assert second_res.status_code == 201
        assert second_res.json()["post_id"] == post_id

        # 6. Reorder images and update alt text
        img1_id = staged_img["id"]
        img2_id = second_res.json()["id"]
        reorder_res = client.put(
            f"/api/posts/{post_id}/images/reorder",
            json={"image_ids": [img2_id, img1_id]},
        )
        assert reorder_res.status_code == 200
        assert [i["id"] for i in reorder_res.json()] == [img2_id, img1_id]

        alt_res = client.patch(
            f"/api/images/{img2_id}",
            json={"alt_text": "Updated chart description"},
        )
        assert alt_res.status_code == 200
        assert alt_res.json()["alt_text"] == "Updated chart description"

        # 7. Enforce 9-image limit on post
        for idx in range(7):
            up = client.post(
                f"/api/posts/{post_id}/images",
                files={"file": (f"extra_{idx}.png", png_bytes, "image/png")},
            )
            assert up.status_code == 201

        tenth = client.post(
            f"/api/posts/{post_id}/images",
            files={"file": ("tenth.png", png_bytes, "image/png")},
        )
        assert tenth.status_code == 400
        assert "9" in tenth.json()["detail"]

        # 8. Delete an image and verify file is removed
        del_res = client.delete(f"/api/images/{img1_id}")
        assert del_res.status_code == 204
        assert client.get(f"/api/images/{img1_id}/file").status_code == 404
        post_after = client.get(f"/api/posts/{post_id}").json()
        assert len(post_after["images"]) == 8

    get_settings.cache_clear()

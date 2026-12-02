"""Phase 7 tests: LinkedIn escaping, Fernet encryption, OAuth, text/image/multiImage publish, safety."""

import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from cryptography.fernet import Fernet
from PIL import Image as PILImage

from app.services.linkedin import decrypt_token, encrypt_token, escape_commentary
from app.tests.test_phase2_graph import _make_test_client, _parse_sse


def _make_png_bytes() -> bytes:
    """Create a tiny valid PNG."""
    img = PILImage.new("RGB", (24, 24), color=(22, 163, 74))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_escape_commentary_preserves_hashtags_and_escapes_reserved() -> None:
    """Reserved Little Text characters are escaped while #hashtags remain intact."""
    raw = (
        "Release (v2.0) for C# & [AI] {agents} | @dev <tag> *bold* _it_ ~approx\\path\n"
        "Item #1 wins.\n\n"
        "#AgenticAI #Backend_2026"
    )
    escaped = escape_commentary(raw)
    assert r"\(v2.0\)" in escaped
    assert r"C\#" in escaped
    assert r"\#1" in escaped
    assert r"\[AI\]" in escaped
    assert r"\{agents\}" in escaped
    assert r"\|" in escaped
    assert r"\@dev" in escaped
    assert r"\<tag\>" in escaped
    assert r"\*bold\*" in escaped
    assert r"\_it\_" in escaped
    assert r"\~approx\\path" in escaped
    assert "#AgenticAI" in escaped
    assert "#Backend_2026" in escaped
    assert r"\#AgenticAI" not in escaped


def test_token_fernet_encryption_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    """Access tokens encrypt and decrypt cleanly using APP_SECRET_KEY."""
    monkeypatch.setenv("APP_SECRET_KEY", Fernet.generate_key().decode())
    from app.config import get_settings

    get_settings.cache_clear()
    ct = encrypt_token("secret-linkedin-token-123")
    assert b"secret-linkedin-token-123" not in ct
    assert decrypt_token(ct) == "secret-linkedin-token-123"
    get_settings.cache_clear()


def test_phase7_oauth_publish_text_single_multi_errors_and_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end mocked LinkedIn OAuth + text, single-image, multi-image, idempotency, 401, and publish_request safety."""
    monkeypatch.setenv("APP_SECRET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("LINKEDIN_CLIENT_ID", "li-client-id")
    monkeypatch.setenv("LINKEDIN_CLIENT_SECRET", "li-client-secret")
    monkeypatch.setenv("LINKEDIN_REDIRECT_URI", "http://localhost:8000/api/linkedin/callback")
    monkeypatch.setenv("LINKEDIN_API_VERSION", "202611")
    monkeypatch.setenv("DRY_RUN", "false")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    from app.config import get_settings

    get_settings.cache_clear()

    async def fake_invoke_llm(_role: str, messages: list[Any], **_kwargs: Any) -> str:
        prompt_text = str(messages[0].content)
        lower = prompt_text.lower()
        if "intent classifier" in lower:
            latest = (
                prompt_text.split("Latest user message:", 1)[-1]
                .split("Classify the latest user message", 1)[0]
                .lower()
            )
            if "post it" in latest:
                return json.dumps(
                    {
                        "type": "publish_request",
                        "topic": "",
                        "instructions": "",
                        "needs_research": False,
                        "target_post_id": None,
                    }
                )
            return json.dumps(
                {
                    "type": "new_post",
                    "topic": "LinkedIn API Test",
                    "instructions": "",
                    "needs_research": False,
                    "target_post_id": None,
                }
            )
        if "review this linkedin post draft" in lower:
            return json.dumps({"passed": True, "issues": []})
        if "write a high-craft linkedin post" in lower:
            return (
                "Testing LinkedIn REST API (v202611) with C# & Rust.\n\n"
                "Structured payloads keep publishing reliable.\n\n"
                "#LinkedInAPI #Engineering #Automation"
            )
        if "summarize this linkedin post" in lower:
            return "Covers reliable LinkedIn REST API publishing."
        return "LinkedIn Publish Thread"

    for mod in (
        "app.graph.nodes.route_intent.invoke_llm",
        "app.graph.nodes.draft.invoke_llm",
        "app.graph.nodes.critique.invoke_llm",
        "app.graph.nodes.chat_reply.invoke_llm",
        "app.graph.nodes.save_memory.invoke_llm",
        "app.graph.nodes.summarize_if_needed.invoke_llm",
    ):
        monkeypatch.setattr(mod, fake_invoke_llm)

    app_db = tmp_path / "li.db"
    checkpoint_db = tmp_path / "checkpoints.db"

    with respx.mock(assert_all_called=False) as mock_http:
        # Mock OAuth token & userinfo
        mock_http.post("https://www.linkedin.com/oauth/v2/accessToken").mock(
            return_value=httpx.Response(
                200,
                json={"access_token": "tok-abc", "expires_in": 5184000, "scope": "openid profile w_member_social"},
            )
        )
        mock_http.get("https://api.linkedin.com/v2/userinfo").mock(
            return_value=httpx.Response(200, json={"sub": "member42", "name": "Victor Doom"})
        )

        with _make_test_client(app_db, checkpoint_db) as client:
            # 1. OAuth login -> callback -> status
            login_res = client.get("/api/linkedin/login", follow_redirects=False)
            assert login_res.status_code == 302
            parsed_url = urlparse(login_res.headers["location"])
            state_param = parse_qs(parsed_url.query)["state"][0]

            cb_res = client.get(
                "/api/linkedin/callback",
                params={"code": "auth-code-1", "state": state_param},
                follow_redirects=False,
            )
            assert cb_res.status_code == 302
            assert "linkedin=connected" in cb_res.headers["location"]

            st = client.get("/api/linkedin/status").json()
            assert st["connected"] is True
            assert st["name"] == "Victor Doom"
            assert st["person_urn"] == "urn:li:person:member42"
            assert "tok-abc" not in json.dumps(st)

            # 2. Text-only publish with DRY_RUN=false
            t1 = client.post("/api/threads", json={"mode": "chat", "title": "Text Pub"}).json()
            client.post(f"/api/threads/{t1['id']}/messages", json={"content": "Write a post"})

            # Typing "post it" while draft pending must NOT publish (treats as regenerate feedback, never calls /rest/posts)
            # Test publish_request in a thread with NO pending interrupt:
            t_safe = client.post("/api/threads", json={"mode": "chat", "title": "Safe"}).json()
            post_route = mock_http.post("https://api.linkedin.com/rest/posts").mock(
                return_value=httpx.Response(
                    201, headers={"x-restli-id": "urn:li:share:1001"}, json={}
                )
            )
            safe_res = client.post(
                f"/api/threads/{t_safe['id']}/messages",
                json={"content": "post it"},
            )
            assert safe_res.status_code == 200
            assert post_route.call_count == 0

            # Now approve & confirm_publish=True on t1
            res_pub1 = client.post(
                f"/api/threads/{t1['id']}/resume",
                json={"action": "approve", "confirm_publish": True},
            )
            assert res_pub1.status_code == 200
            assert post_route.call_count == 1
            sent_req = post_route.calls[0].request
            assert sent_req.headers["LinkedIn-Version"] == "202611"
            assert sent_req.headers["X-Restli-Protocol-Version"] == "2.0.0"
            sent_body = json.loads(sent_req.content.decode())
            assert sent_body["author"] == "urn:li:person:member42"
            assert r"\(v202611\)" in sent_body["commentary"]
            assert r"C\#" in sent_body["commentary"]
            assert "#LinkedInAPI" in sent_body["commentary"]
            assert "content" not in sent_body

            t1_state = client.get(f"/api/threads/{t1['id']}/state").json()
            assert t1_state["current_post"]["linkedin_urn"] == "urn:li:share:1001"
            assert (
                t1_state["current_post"]["linkedin_url"]
                == "https://www.linkedin.com/feed/update/urn:li:share:1001/"
            )

            # 3. Single-image post
            t2 = client.post("/api/threads", json={"mode": "chat", "title": "Single Img"}).json()
            client.post(f"/api/threads/{t2['id']}/messages", json={"content": "Write a post"})
            t2_post_id = client.get(f"/api/threads/{t2['id']}/state").json()["current_post"]["id"]
            up_single = client.post(
                f"/api/posts/{t2_post_id}/images",
                files={"file": ("one.png", _make_png_bytes(), "image/png")},
                data={"alt_text": "Architecture diagram"},
            )
            assert up_single.status_code == 201, up_single.text

            init_route = mock_http.post(
                "https://api.linkedin.com/rest/images?action=initializeUpload"
            ).mock(
                side_effect=[
                    httpx.Response(
                        200,
                        json={
                            "value": {
                                "uploadUrl": "https://upload.linkedin.test/img1",
                                "image": "urn:li:image:111",
                            }
                        },
                    ),
                    httpx.Response(
                        200,
                        json={
                            "value": {
                                "uploadUrl": "https://upload.linkedin.test/img2",
                                "image": "urn:li:image:222",
                            }
                        },
                    ),
                    httpx.Response(
                        200,
                        json={
                            "value": {
                                "uploadUrl": "https://upload.linkedin.test/img3",
                                "image": "urn:li:image:333",
                            }
                        },
                    ),
                ]
            )
            mock_http.put("https://upload.linkedin.test/img1").mock(
                return_value=httpx.Response(201)
            )
            mock_http.put("https://upload.linkedin.test/img2").mock(
                return_value=httpx.Response(201)
            )
            mock_http.put("https://upload.linkedin.test/img3").mock(
                return_value=httpx.Response(201)
            )
            post_route2 = mock_http.post("https://api.linkedin.com/rest/posts").mock(
                side_effect=[
                    httpx.Response(201, headers={"x-restli-id": "urn:li:share:2002"}, json={}),
                    httpx.Response(201, headers={"x-restli-id": "urn:li:share:3003"}, json={}),
                ]
            )
            post_route2.calls.clear()

            res_t2 = client.post(
                f"/api/threads/{t2['id']}/resume",
                json={"action": "approve", "confirm_publish": True},
            )
            assert not any(n == "error" for n, _ in _parse_sse(res_t2.text)), res_t2.text
            single_body = json.loads(post_route2.calls[0].request.content.decode())
            assert single_body["content"] == {
                "media": {"id": "urn:li:image:111", "altText": "Architecture diagram"}
            }

            # 4. Multi-image post (2 images -> content.multiImage.images)
            t3 = client.post("/api/threads", json={"mode": "chat", "title": "Multi Img"}).json()
            client.post(f"/api/threads/{t3['id']}/messages", json={"content": "Write a post"})
            t3_post_id = client.get(f"/api/threads/{t3['id']}/state").json()["current_post"]["id"]
            for idx in range(2):
                up_m = client.post(
                    f"/api/posts/{t3_post_id}/images",
                    files={"file": (f"m{idx}.png", _make_png_bytes(), "image/png")},
                    data={"alt_text": f"Slide {idx + 1}"},
                )
                assert up_m.status_code == 201, up_m.text

            client.post(
                f"/api/threads/{t3['id']}/resume",
                json={"action": "approve", "confirm_publish": True},
            )
            assert init_route.call_count == 3
            multi_body = json.loads(post_route2.calls[1].request.content.decode())
            assert multi_body["content"] == {
                "multiImage": {
                    "images": [
                        {"id": "urn:li:image:222", "altText": "Slide 1"},
                        {"id": "urn:li:image:333", "altText": "Slide 2"},
                    ]
                }
            }

            # 5. Image upload failure aborts BEFORE posting and keeps post in approved state
            t4 = client.post("/api/threads", json={"mode": "chat", "title": "Img Fail"}).json()
            client.post(f"/api/threads/{t4['id']}/messages", json={"content": "Write a post"})
            t4_post_id = client.get(f"/api/threads/{t4['id']}/state").json()["current_post"]["id"]
            client.post(
                f"/api/posts/{t4_post_id}/images",
                files={"file": ("fail.png", _make_png_bytes(), "image/png")},
            )
            mock_http.post(
                "https://api.linkedin.com/rest/images?action=initializeUpload"
            ).mock(return_value=httpx.Response(500, text="Upload init failed"))
            post_should_not_run = mock_http.post("https://api.linkedin.com/rest/posts").mock(
                return_value=httpx.Response(201, headers={"x-restli-id": "urn:li:share:9999"})
            )
            post_should_not_run.calls.clear()

            fail_res = client.post(
                f"/api/threads/{t4['id']}/resume",
                json={"action": "approve", "confirm_publish": True},
            )
            assert post_should_not_run.call_count == 0
            fail_events = _parse_sse(fail_res.text)
            assert any(name == "error" for name, _ in fail_events)
            t4_post = client.get(f"/api/posts/{t4_post_id}").json()
            assert t4_post["status"] == "approved"
            assert t4_post["linkedin_urn"] is None

            # 5b. Previously approved post can be published later via POST /api/posts/{id}/publish
            mock_http.post("https://api.linkedin.com/rest/images?action=initializeUpload").mock(
                return_value=httpx.Response(
                    200,
                    json={
                        "value": {
                            "uploadUrl": "https://upload.linkedin.test/img4",
                            "image": "urn:li:image:444",
                        }
                    },
                )
            )
            mock_http.put("https://upload.linkedin.test/img4").mock(
                return_value=httpx.Response(201)
            )
            post_approved_route = mock_http.post("https://api.linkedin.com/rest/posts").mock(
                return_value=httpx.Response(201, headers={"x-restli-id": "urn:li:share:4004"}, json={})
            )
            pub_saved = client.post(
                f"/api/posts/{t4_post_id}/publish",
                json={"confirm_publish": True},
            )
            assert pub_saved.status_code == 200, pub_saved.text
            assert post_approved_route.call_count == 1
            assert pub_saved.json()["post"]["status"] == "published"
            assert pub_saved.json()["post"]["linkedin_urn"] == "urn:li:share:4004"

            # 6. 401 disconnects LinkedIn account cleanly
            t5 = client.post("/api/threads", json={"mode": "chat", "title": "401 Test"}).json()
            client.post(f"/api/threads/{t5['id']}/messages", json={"content": "Write a post"})
            mock_http.post("https://api.linkedin.com/rest/posts").mock(
                return_value=httpx.Response(401, json={"message": "Revoked token"})
            )
            res_401 = client.post(
                f"/api/threads/{t5['id']}/resume",
                json={"action": "approve", "confirm_publish": True},
            )
            assert any(name == "error" for name, _ in _parse_sse(res_401.text))
            assert client.get("/api/linkedin/status").json()["connected"] is False

    get_settings.cache_clear()

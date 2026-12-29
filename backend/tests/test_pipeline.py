from __future__ import annotations

import hashlib
import io
import os
import sys
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.chain_service import ChainService
from app import pipeline_api
from app.content_service import compute_post_hash
from app.face_service import encode_face_with_box, find_best_match, serialize_encoding
from app.main import app
from app.models import Post
from app.web_search_service import WebMatch
from conftest import TEST_ADMIN_PASSWORD


def png_bytes() -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", (12, 12), (90, 130, 160)).save(stream, format="PNG")
    return stream.getvalue()


def test_face_encoding_on_known_image(monkeypatch: pytest.MonkeyPatch) -> None:
    expected = np.linspace(-0.5, 0.5, 128, dtype=np.float32)
    stub = SimpleNamespace(
        face_locations=lambda _rgb, model: [(1, 10, 10, 1)],
        face_encodings=lambda _rgb, _boxes: [expected],
    )
    monkeypatch.setitem(sys.modules, "face_recognition", stub)

    result = encode_face_with_box(png_bytes())

    np.testing.assert_allclose(result.encoding, expected)
    assert result.box == (1, 10, 10, 1)
    assert result.provider == "face_recognition"


def test_best_match_uses_closest_authorized_encoding() -> None:
    query = np.zeros(128, dtype=np.float32)
    close = SimpleNamespace(face_encoding=serialize_encoding(np.full(128, 0.01)))
    far = SimpleNamespace(face_encoding=serialize_encoding(np.full(128, 0.2)))

    result = find_best_match(query, [far, close], tolerance=0.6)

    assert result is not None
    assert result[0] is close
    assert result[1] == pytest.approx(np.sqrt(128) * 0.01)


def test_content_hash_covers_image_and_metadata(tmp_path) -> None:
    image = tmp_path / "owned.jpg"
    image.write_bytes(b"authorized image bytes")
    post = Post(
        id=1,
        image_path=str(image),
        caption="Original caption",
        author="Owner",
        source_url="https://example.test/post/1",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        face_encoding=b"unused",
    )
    first = compute_post_hash(post)
    assert len(first) == 32

    post.caption = "Tampered caption"
    assert compute_post_hash(post) != first
    post.caption = "Original caption"
    image.write_bytes(b"modified image bytes")
    assert compute_post_hash(post) != first


def test_scan_rejects_non_image_with_structured_error() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/scan", files={"image": ("notes.txt", b"not an image", "text/plain")}
        )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Upload a JPEG, PNG, or WebP image.",
        "code": "INVALID_IMAGE_TYPE",
    }


def test_live_search_pipeline_persists_provider_results(monkeypatch) -> None:
    face = SimpleNamespace(
        encoding=np.zeros(128),
        box=(1, 10, 10, 1),
        provider="face_recognition",
    )
    monkeypatch.setattr(pipeline_api, "settings", replace(pipeline_api.settings, serpapi_api_key="test-key"))
    monkeypatch.setattr(pipeline_api, "encode_face_with_box", lambda *_args, **_kwargs: face)
    monkeypatch.setattr(pipeline_api, "prepare_face_image", lambda *_args: b"cropped-face")

    async def fake_search(_image: bytes, api_key: str) -> list[WebMatch]:
        assert api_key == "test-key"
        return [WebMatch(
            title="Public event post",
            source="Instagram",
            source_url="https://www.instagram.com/p/example/",
            image_url="https://images.example.test/post.jpg",
            exact_match=True,
        )]

    monkeypatch.setattr(pipeline_api, "search_web", fake_search)
    with TestClient(app) as client:
        login = client.post("/api/admin/login", json={"email": "admin@faceverify.local", "password": TEST_ADMIN_PASSWORD})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = client.post(
            "/api/admin/pipeline/search",
            headers=headers,
            files={"image": ("face.jpg", png_bytes(), "image/jpeg")},
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["face_detected"] is True
    assert body["search_provider"] == "Google Lens via SerpAPI"
    assert body["results"][0]["source_url"].startswith("https://www.instagram.com/")
    assert body["results"][0]["content_hash"].startswith("0x")


def test_pipeline_requires_live_search_configuration(monkeypatch) -> None:
    monkeypatch.setattr(pipeline_api, "settings", replace(pipeline_api.settings, serpapi_api_key=None))
    with TestClient(app) as client:
        login = client.post("/api/admin/login", json={"email": "admin@faceverify.local", "password": TEST_ADMIN_PASSWORD})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = client.post(
            "/api/admin/pipeline/search",
            headers=headers,
            files={"image": ("face.jpg", png_bytes(), "image/jpeg")},
        )

    assert response.status_code == 503
    assert response.json()["code"] == "SEARCH_NOT_CONFIGURED"


@pytest.mark.chain
@pytest.mark.skipif(
    os.getenv("RUN_CHAIN_TESTS") != "1",
    reason="Set RUN_CHAIN_TESTS=1 with a deployed local contract to run this test.",
)
def test_register_and_verify_against_local_chain() -> None:
    service = ChainService()
    content_hash = hashlib.sha256(os.urandom(32)).digest()
    receipt = service.register_hash(content_hash, "face-verify-chain://tests/1")
    record = service.verify_hash(content_hash)

    assert int(receipt["status"]) == 1
    assert record is not None
    assert record.metadata_uri == "face-verify-chain://tests/1"

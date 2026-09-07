from __future__ import annotations

import io
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
from PIL import Image


class WebSearchError(RuntimeError):
    pass


@dataclass(frozen=True)
class WebMatch:
    title: str
    source: str
    source_url: str
    image_url: str | None
    exact_match: bool


SOCIAL_HOSTS = (
    "instagram.com", "facebook.com", "x.com", "twitter.com", "linkedin.com",
    "tiktok.com", "youtube.com", "reddit.com", "pinterest.com",
)


def prepare_face_image(payload: bytes, box: tuple[int, int, int, int]) -> bytes:
    image = Image.open(io.BytesIO(payload)).convert("RGB")
    top, right, bottom, left = box
    width, height = image.size
    padding = max(right - left, bottom - top) // 3
    crop = image.crop((max(0, left - padding), max(0, top - padding), min(width, right + padding), min(height, bottom + padding)))
    crop.thumbnail((900, 900))
    for quality in (88, 76, 64):
        stream = io.BytesIO()
        crop.save(stream, format="JPEG", quality=quality, optimize=True)
        if stream.tell() <= 500_000:
            return stream.getvalue()
    raise WebSearchError("The detected face could not be prepared within the search provider's 500 KB limit.")


async def search_web(face_image: bytes, api_key: str) -> list[WebMatch]:
    timeout = httpx.Timeout(45.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        upload = await client.post(
            "https://serpapi.com/image",
            data={"api_key": api_key},
            files={"image": ("face.jpg", face_image, "image/jpeg")},
        )
        upload.raise_for_status()
        upload_data = upload.json()
        if upload_data.get("error") or not upload_data.get("image_id"):
            raise WebSearchError(upload_data.get("error", "The search image upload failed."))
        response = await client.get(
            "https://serpapi.com/search.json",
            params={
                "engine": "google_lens",
                "image_id": upload_data["image_id"],
                "type": "visual_matches",
                "safe": "active",
                "no_cache": "true",
                "api_key": api_key,
            },
        )
        response.raise_for_status()
        data = response.json()
    if data.get("error"):
        raise WebSearchError(data["error"])
    matches: list[WebMatch] = []
    for item in data.get("visual_matches", []):
        link = str(item.get("link") or "")
        title = str(item.get("title") or "").strip()
        if not title or urlparse(link).scheme not in {"http", "https"}:
            continue
        matches.append(WebMatch(
            title=title[:500],
            source=str(item.get("source") or urlparse(link).netloc)[:120],
            source_url=link[:2048],
            image_url=str(item.get("image") or item.get("thumbnail") or "")[:2048] or None,
            exact_match=bool(item.get("exact_matches", False)),
        ))
    matches.sort(key=lambda match: (not any(host in urlparse(match.source_url).netloc.lower() for host in SOCIAL_HOSTS), not match.exact_match))
    return matches[:10]

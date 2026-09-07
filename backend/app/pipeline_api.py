from __future__ import annotations

import asyncio
import hashlib
import json

import httpx
from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .access_api import require_admin
from .chain_service import ChainService, ChainServiceError, HashAlreadyRegisteredError, explorer_url
from .config import get_settings
from .database import get_session
from .errors import AppError
from .face_service import FaceServiceError, encode_face_with_box
from .models import AccessSession, AuditEvent, DiscoveredContent, DiscoveryProof
from .schemas import DiscoveryAnchorResponse, DiscoveryResponse, DiscoveryVerifyResponse, PipelineSearchResponse
from .web_search_service import WebSearchError, prepare_face_image, search_web


router = APIRouter()
settings = get_settings()
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def content_digest(content: DiscoveredContent) -> bytes:
    canonical = json.dumps(
        {
            "exact_match": content.exact_match,
            "image_url": content.image_url,
            "search_provider": content.search_provider,
            "source": content.source,
            "source_url": content.source_url,
            "title": content.title,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).digest()


def discovery_response(content: DiscoveredContent) -> DiscoveryResponse:
    return DiscoveryResponse(
        id=content.id,
        title=content.title,
        source=content.source,
        source_url=content.source_url,
        image_url=content.image_url,
        exact_match=content.exact_match,
        content_hash=content.content_hash,
        discovered_at=content.discovered_at,
    )


@router.post("/api/admin/pipeline/search", response_model=PipelineSearchResponse)
async def pipeline_search(
    image: UploadFile = File(...),
    _: AccessSession = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> PipelineSearchResponse:
    if not settings.serpapi_api_key:
        raise AppError(
            "Configure SERPAPI_API_KEY before running a live web search.",
            "SEARCH_NOT_CONFIGURED",
            503,
        )
    if not image.content_type or not image.content_type.startswith("image/"):
        raise AppError("Upload a JPEG, PNG, or WebP image.", "INVALID_IMAGE_TYPE", 400)
    payload = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        raise AppError("Image must be 10 MB or smaller.", "IMAGE_TOO_LARGE", 413)
    try:
        face = await asyncio.to_thread(encode_face_with_box, payload, require_single=True)
        prepared = await asyncio.to_thread(prepare_face_image, payload, face.box)
        matches = await search_web(prepared, settings.serpapi_api_key)
    except FaceServiceError as exc:
        raise AppError(str(exc), "FACE_DETECTION_FAILED", 400) from exc
    except (WebSearchError, httpx.HTTPError) as exc:
        raise AppError(f"Live image search failed: {exc}", "WEB_SEARCH_FAILED", 502) from exc
    if not matches:
        raise AppError(
            "Google Lens returned no matching web results for this face.",
            "NO_WEB_MATCH",
            404,
        )

    discoveries: list[DiscoveredContent] = []
    for match in matches:
        content = DiscoveredContent(
            title=match.title,
            source=match.source,
            source_url=match.source_url,
            image_url=match.image_url,
            search_provider="Google Lens via SerpAPI",
            exact_match=match.exact_match,
            content_hash="pending",
        )
        content.content_hash = f"0x{content_digest(content).hex()}"
        session.add(content)
        discoveries.append(content)
    session.add(AuditEvent(event_type="web_face_search", result="success", actor_role="admin"))
    await session.commit()
    for content in discoveries:
        await session.refresh(content)
    return PipelineSearchResponse(
        face_provider=face.provider,
        search_provider="Google Lens via SerpAPI",
        result_count=len(discoveries),
        results=[discovery_response(content) for content in discoveries],
    )


@router.post("/api/admin/pipeline/{discovery_id}/anchor", response_model=DiscoveryAnchorResponse)
async def anchor_discovery(
    discovery_id: int,
    _: AccessSession = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> DiscoveryAnchorResponse:
    content = await session.get(DiscoveredContent, discovery_id)
    if content is None:
        raise AppError("Discovered content not found.", "DISCOVERY_NOT_FOUND", 404)
    existing = await session.scalar(
        select(DiscoveryProof).where(DiscoveryProof.discovery_id == discovery_id)
    )
    if existing is not None:
        return DiscoveryAnchorResponse(
            discovery_id=discovery_id,
            content_hash=existing.content_hash,
            tx_hash=existing.tx_hash,
            block_number=existing.block_number,
            contract_address=existing.contract_address,
            explorer_url=None,
        )
    digest = content_digest(content)
    chain = ChainService()
    try:
        receipt = await asyncio.to_thread(
            chain.register_hash, digest, f"etherface://web-discovery/{content.id}"
        )
        chain_id = await asyncio.to_thread(lambda: chain.web3.eth.chain_id)
    except HashAlreadyRegisteredError as exc:
        raise AppError(str(exc), "HASH_ALREADY_REGISTERED", 409) from exc
    except ChainServiceError as exc:
        raise AppError(str(exc), "CHAIN_UNAVAILABLE", 503) from exc
    tx_hash = receipt["transactionHash"].hex()
    if not tx_hash.startswith("0x"):
        tx_hash = f"0x{tx_hash}"
    proof = DiscoveryProof(
        discovery_id=content.id,
        content_hash=f"0x{digest.hex()}",
        tx_hash=tx_hash,
        block_number=int(receipt["blockNumber"]),
        contract_address=chain.contract_address,
    )
    session.add(proof)
    session.add(AuditEvent(event_type="blockchain_anchor", result="success", actor_role="admin"))
    await session.commit()
    return DiscoveryAnchorResponse(
        discovery_id=content.id,
        content_hash=proof.content_hash,
        tx_hash=proof.tx_hash,
        block_number=proof.block_number,
        contract_address=proof.contract_address,
        explorer_url=explorer_url(proof.tx_hash, chain_id),
    )


@router.get("/api/admin/pipeline/{discovery_id}/verify", response_model=DiscoveryVerifyResponse)
async def verify_discovery(
    discovery_id: int,
    _: AccessSession = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> DiscoveryVerifyResponse:
    content = await session.get(DiscoveredContent, discovery_id)
    proof = await session.scalar(
        select(DiscoveryProof).where(DiscoveryProof.discovery_id == discovery_id)
    )
    if content is None or proof is None:
        raise AppError("Anchor this discovery before verifying it.", "PROOF_NOT_FOUND", 404)
    digest = content_digest(content)
    local_hash = f"0x{digest.hex()}"
    try:
        record = await asyncio.to_thread(ChainService().verify_hash, digest)
    except ChainServiceError as exc:
        raise AppError(str(exc), "CHAIN_UNAVAILABLE", 503) from exc
    verified = record is not None and local_hash == proof.content_hash
    return DiscoveryVerifyResponse(
        discovery_id=discovery_id,
        verified=verified,
        local_hash=local_hash,
        on_chain_hash=proof.content_hash if record else None,
        submitter=record.submitter if record else None,
        blockchain_timestamp=record.timestamp if record else None,
        status="verified" if verified else "mismatch",
    )

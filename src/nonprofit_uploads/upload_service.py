from __future__ import annotations

import hashlib
import re
from enum import Enum
from collections.abc import Callable, Mapping
from typing import Any, Protocol

try:
    from pydantic import BaseModel
except ModuleNotFoundError:  # Keep the policy module usable in the bare test runner.
    class BaseModel:
        def __init__(self, **values: Any) -> None:
            annotations: dict[str, Any] = {}
            for base in reversed(type(self).__mro__):
                annotations.update(getattr(base, "__annotations__", {}))
            for name in annotations:
                if name in values:
                    setattr(self, name, values[name])
                elif hasattr(type(self), name):
                    setattr(self, name, getattr(type(self), name))


class PutSigner(Protocol):
    presign_put: Callable[..., Mapping[str, Any]]


class AssetKind(str, Enum):
    DONOR_RECEIPT = "donor_receipt"
    VOLUNTEER_REMINDER = "volunteer_reminder"
    CAMPAIGN_REPORT = "campaign_report"


class UploadRequest(BaseModel):
    asset_kind: AssetKind
    organization_id: str
    record_id: str
    filename: str
    content_type: str
    size_bytes: int
    request_id: str

    def __init__(
        self,
        *,
        asset_kind: AssetKind | str,
        organization_id: str,
        record_id: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        request_id: str,
    ) -> None:
        super().__init__(
            asset_kind=asset_kind,
            organization_id=organization_id,
            record_id=record_id,
            filename=filename,
            content_type=content_type,
            size_bytes=size_bytes,
            request_id=request_id,
        )
        self.asset_kind = AssetKind(asset_kind)
        self.organization_id = _validate_identifier("organization_id", organization_id, 2, 64)
        self.record_id = _validate_identifier("record_id", record_id, 2, 64)
        self.filename = _validate_text("filename", filename, 1, 180)
        self.content_type = content_type
        if size_bytes <= 0:
            raise ValueError("size_bytes must be greater than 0")
        self.size_bytes = size_bytes
        self.request_id = _validate_identifier("request_id", request_id, 8, 100)


class UploadTicket(BaseModel):
    upload_url: str
    method: str = "PUT"
    object_key: str
    content_type: str
    expires_seconds: int


class UploadPolicyError(ValueError):
    pass


def _validate_text(name: str, value: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str) or not minimum <= len(value) <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum} characters")
    return value


def _validate_identifier(name: str, value: str, minimum: int, maximum: int) -> str:
    value = _validate_text(name, value, minimum, maximum)
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", value):
        raise ValueError(f"{name} contains invalid characters")
    return value


POLICIES: dict[AssetKind, tuple[frozenset[str], int]] = {
    AssetKind.DONOR_RECEIPT: (frozenset({"application/pdf", "image/jpeg", "image/png"}), 8_000_000),
    AssetKind.VOLUNTEER_REMINDER: (frozenset({"application/pdf", "image/jpeg", "image/png"}), 4_000_000),
    AssetKind.CAMPAIGN_REPORT: (frozenset({"application/pdf", "text/csv"}), 20_000_000),
}


def build_object_key(request: UploadRequest) -> str:
    clean_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", request.filename).strip(".-") or "asset"
    return f"{request.organization_id}/{request.asset_kind.value}/{request.record_id}/{clean_name}"


def issue_upload_ticket(
    request: UploadRequest,
    storage: PutSigner,
    bucket: str,
) -> UploadTicket:
    allowed_types, max_size = POLICIES[request.asset_kind]
    if request.content_type not in allowed_types:
        raise UploadPolicyError(f"{request.content_type} is not accepted for {request.asset_kind.value}")
    if request.size_bytes > max_size:
        raise UploadPolicyError(f"{request.asset_kind.value} exceeds its {max_size}-byte upload limit")

    object_key = build_object_key(request)
    stable_id = hashlib.sha256(f"{request.request_id}:{object_key}".encode()).hexdigest()
    signed = storage.presign_put(
        bucket,
        object_key,
        content_type=request.content_type,
        max_bytes=request.size_bytes,
        idempotency_key=stable_id,
        expires_seconds=600,
    )
    return UploadTicket(
        upload_url=str(signed["url"]),
        object_key=object_key,
        content_type=request.content_type,
        expires_seconds=600,
    )

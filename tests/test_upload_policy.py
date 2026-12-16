from typing import Any

import pytest

from nonprofit_uploads.upload_service import UploadPolicyError, UploadRequest, issue_upload_ticket


class RecordingStorage:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def presign_put(self, bucket: str, key: str, **body: Any) -> dict[str, str]:
        self.calls.append({"bucket": bucket, "key": key, **body})
        return {"url": "https://uploads.example/signed-receipt"}


def test_receipt_gets_scoped_put_ticket() -> None:
    storage = RecordingStorage()
    request = UploadRequest(
        asset_kind="donor_receipt",
        organization_id="river-aid",
        record_id="donation-1042",
        filename="March receipt.pdf",
        content_type="application/pdf",
        size_bytes=240_000,
        request_id="web-req-1042",
    )

    ticket = issue_upload_ticket(request, storage, "nonprofit-assets")  # type: ignore[arg-type]

    assert ticket.method == "PUT"
    assert ticket.object_key == "river-aid/donor_receipt/donation-1042/March-receipt.pdf"
    assert storage.calls[0]["max_bytes"] == 240_000
    assert storage.calls[0]["content_type"] == "application/pdf"
    assert len(storage.calls[0]["idempotency_key"]) == 64


def test_campaign_report_rejects_an_image_before_signing() -> None:
    storage = RecordingStorage()
    request = UploadRequest(
        asset_kind="campaign_report",
        organization_id="river-aid",
        record_id="spring-drive",
        filename="totals.png",
        content_type="image/png",
        size_bytes=80_000,
        request_id="web-req-2048",
    )

    with pytest.raises(UploadPolicyError, match="not accepted"):
        issue_upload_ticket(request, storage, "nonprofit-assets")  # type: ignore[arg-type]

    assert storage.calls == []


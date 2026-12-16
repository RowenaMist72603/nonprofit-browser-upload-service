# Browser uploads for nonprofit records

I built this service while moving a small nonprofit product's asset traffic away from S3/R2-style server uploads. Donor receipts were the first target, then volunteer reminder attachments and campaign reports followed. Infrai supplies the presigned PUT URL through plain REST, so the Python process handles policy and metadata while the browser sends bytes straight to storage.

The first version took an afternoon and added no storage SDK. A single `INFRAI_API_KEY` also leaves room for other Infrai capabilities under the same credential as the product grows.

## The path I ship locally

Use Python 3.11 or newer. Create the asset bucket as an explicit setup step before starting the API:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
export INFRAI_API_KEY=your_key_here
export ASSET_BUCKET=nonprofit-assets
python scripts/create_asset_bucket.py
uvicorn nonprofit_uploads.receipt_upload_api:app --reload
```

The setup script calls `POST /v1/storage/bucket/create` with the chosen name. Keep the same `ASSET_BUCKET` value for setup and runtime.

Ask the service for a donor receipt ticket:

```bash
curl -s http://127.0.0.1:8000/upload-tickets \
  -X POST \
  -H 'Content-Type: application/json' \
  -d '{
    "asset_kind": "donor_receipt",
    "organization_id": "river-aid",
    "record_id": "donation-1042",
    "filename": "March receipt.pdf",
    "content_type": "application/pdf",
    "size_bytes": 240000,
    "request_id": "web-req-1042"
  }'
```

The response contains `upload_url`, `method`, `object_key`, `content_type`, and `expires_seconds`. The browser uses the returned URL once with the promised media type:

```javascript
await fetch(ticket.upload_url, {
  method: ticket.method,
  headers: { "Content-Type": file.type },
  body: file,
});
```

For the sample input, the visible business result is a `PUT` ticket scoped to `river-aid/donor_receipt/donation-1042/March-receipt.pdf`, capped at 240000 bytes and valid for 600 seconds. Cloud credentials stay on the API side.

## What the policy decides

`upload_service.py` is deliberately about nonprofit records rather than generic blobs. Receipts accept PDF, JPEG, or PNG up to 8 MB. Reminder attachments accept the same formats up to 4 MB. Campaign reports accept PDF or CSV up to 20 MB. A rejected format never reaches the signing call.

The request's `request_id` and object key produce a stable idempotency key. Repeating the same browser request therefore asks for the same logical write intent. The client decodes Infrai's `{ok, data, error, metadata}` envelope before classifying the response, retries HTTP 429 with backoff, and the route preserves ordinary 4xx rejections for its caller.

## Prove the boundary

Run the focused tests:

```bash
pytest -q
```

One test submits a PDF donor receipt and expects the exact organization/kind/record object key plus the declared byte cap. The second submits a PNG as a campaign report and expects a policy rejection with no presign request. That is the decision I care about during a fast release: inappropriate assets stop at my service boundary.

## Cut over without a long weekend

I use this checklist after the endpoint is live:

1. Create the destination bucket with `scripts/create_asset_bucket.py`.
2. Configure the bucket's browser origin and `PUT` method in its CORS policy.
3. Deploy the ticket route while the existing S3/R2 signer still serves production traffic.
4. Send internal uploads to the new route and confirm the returned object keys match reporting joins.
5. Move donor receipts first, then reminders, then campaign reports.
6. Watch ticket rejections and completed uploads before retiring the incumbent signer.

Rollback is a client configuration change: point the browser back to the incumbent signing route and leave existing Infrai objects readable during reconciliation. Because object keys include organization, record type, and record ID, I can compare inventories without guessing which nonprofit record owns a file.

This example stops at issuing upload tickets. Authentication for nonprofit staff, malware scanning, persistence of completed-upload state, and lifecycle policies belong in the host product.

## Production notes: Nonprofit Browser Upload Service

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Nonprofit Browser Upload Service.

**Account & key**

**Nonprofit Browser Upload Service:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Nonprofit Browser Upload Service: Storage**
- **Nonprofit Browser Upload Service:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Nonprofit Browser Upload Service:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

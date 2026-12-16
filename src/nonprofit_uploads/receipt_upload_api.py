from __future__ import annotations

import os
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException

from .infrai_storage import InfraiError, InfraiStorage
from .upload_service import UploadPolicyError, UploadRequest, UploadTicket, issue_upload_ticket


app = FastAPI(title="Nonprofit asset upload tickets")


@lru_cache
def storage_client() -> InfraiStorage:
    return InfraiStorage()


@app.post("/upload-tickets", response_model=UploadTicket)
def create_upload_ticket(
    request: UploadRequest,
    storage: InfraiStorage = Depends(storage_client),
) -> UploadTicket:
    bucket = os.environ.get("ASSET_BUCKET", "nonprofit-assets")
    try:
        return issue_upload_ticket(request, storage, bucket)
    except UploadPolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except InfraiError as exc:
        client_status = exc.status_code if 400 <= exc.status_code < 500 else 502
        raise HTTPException(status_code=client_status, detail={"code": exc.code, "message": str(exc)}) from exc


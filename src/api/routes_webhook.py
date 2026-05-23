"""Webhook API routes including endpoint management."""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional

from src.webhook.endpoint_manager import EndpointManager, WebhookEndpoint, EndpointStatus

router = APIRouter()


class RegisterWebhookRequest(BaseModel):
    url: str
    secret: str
    description: Optional[str] = None


class ReEnableRequest(BaseModel):
    endpoint_id: str


@router.post("/webhooks")
async def register_webhook(request: RegisterWebhookRequest, manager: EndpointManager = Depends()):
    import uuid
    endpoint = WebhookEndpoint(
        id=str(uuid.uuid4()),
        url=request.url,
        secret=request.secret,
    )
    manager.register(endpoint)
    return {"endpoint_id": endpoint.id, "status": "active"}


@router.post("/webhooks/{endpoint_id}/re-enable")
async def re_enable_webhook(endpoint_id: str, manager: EndpointManager = Depends()):
    """Re-enable a disabled webhook endpoint (admin only)."""
    success = manager.re_enable(endpoint_id)
    if not success:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    return {"status": "re-enabled"}


@router.get("/webhooks")
async def list_webhooks(manager: EndpointManager = Depends()):
    endpoints = manager.list_all()
    return {
        "endpoints": [
            {
                "id": ep.id,
                "url": ep.url,
                "status": ep.status.value,
                "consecutive_failures": ep.consecutive_failures,
                "disabled_reason": ep.disabled_reason,
            }
            for ep in endpoints
        ]
    }

"""Phase-2 auth, credential, and upload contract checks."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from pydantic import ValidationError

from app.cameras.router import CameraResponse
from app.config.settings import DEFAULT_AUTH_SECRETS, AppSettings, AuthSettings
from app.db.models import CameraSourceType, CameraStatus
from app.detection.router import MAX_UPLOAD_BYTES, _read_upload
from app.rules.router import ThreatRuleUpdate


def test_camera_response_omits_password():
    assert "password" not in CameraResponse.model_fields
    now = datetime.now(timezone.utc)
    response = CameraResponse(
        id=1,
        name="Lobby",
        source_type=CameraSourceType.RTSP,
        source_url="rtsp://cam/stream",
        username="op",
        status=CameraStatus.ONLINE,
        fps=None,
        width=None,
        height=None,
        is_active=True,
        owner_id=1,
        created_at=now,
        updated_at=now,
    )
    payload = response.model_dump()
    assert "password" not in payload
    assert payload["username"] == "op"


def test_default_auth_secret_rejected_outside_development():
    with pytest.raises(ValidationError, match="AUTH_SECRET_KEY"):
        AppSettings(
            environment="production",
            auth=AuthSettings(secret_key=next(iter(DEFAULT_AUTH_SECRETS))),
        )


def test_custom_auth_secret_allowed_in_production():
    settings = AppSettings(
        environment="staging",
        auth=AuthSettings(secret_key="unique-staging-secret-key-min-32-chars"),
    )
    assert settings.environment == "staging"


@pytest.mark.asyncio
async def test_read_upload_rejects_oversize():
    oversize = b"x" * (8 * 1024 + 1)
    upload = UploadFile(filename="clip.mp4", file=BytesIO(oversize))
    with pytest.raises(HTTPException) as exc:
        await _read_upload(upload, limit=8 * 1024)
    assert exc.value.status_code == 413


@pytest.mark.asyncio
async def test_read_upload_accepts_within_limit():
    payload = b"ok-bytes"
    upload = UploadFile(filename="clip.mp4", file=BytesIO(payload))
    assert await _read_upload(upload, limit=MAX_UPLOAD_BYTES) == payload


def test_rule_update_accepts_zone_id():
    update = ThreatRuleUpdate(zone_id=7, name="Updated")
    assert update.model_dump(exclude_unset=True) == {
        "zone_id": 7,
        "name": "Updated",
    }

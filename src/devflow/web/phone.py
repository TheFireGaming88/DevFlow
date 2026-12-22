"""Web endpoints of the Phone page: pairing and the paired phones."""

from __future__ import annotations

import asyncio
import io
from typing import Any
from urllib.parse import quote

import segno
from fastapi import FastAPI, Response
from pydantic import BaseModel, Field

from devflow.mobile.crypto import in_groups
from devflow.mobile.service import MobileService

APP_LINK = "https://github.com/TheFireGaming88/DevFlow/releases/latest/download/DevFlow-Android.apk"


class DeviceChange(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    submit: bool | None = None
    approve: bool | None = None


def qr_svg(text: str) -> bytes:
    """Dark on white in every theme, with the margin that cameras need."""
    out = io.BytesIO()
    segno.make(text, micro=False).save(out, kind="svg", scale=4, border=4, light="#ffffff")
    return out.getvalue()


def register(app: FastAPI, mobile: MobileService) -> None:
    call = asyncio.to_thread

    @app.get("/api/mobile")
    async def phone_state() -> dict[str, Any]:
        return {**(await call(mobile.state)), "app_link": APP_LINK}

    @app.get("/api/mobile/app.svg", include_in_schema=False)
    async def app_code() -> Response:
        return Response(qr_svg(APP_LINK), media_type="image/svg+xml")

    @app.post("/api/mobile/pairing", status_code=201)
    async def start_pairing() -> dict[str, Any]:
        """The only answer that holds the code: it is for the user in front of the PC."""
        pairing = await call(mobile.start_pairing)
        relay = quote(mobile.ctx.settings.mobile.relay, safe="")
        link = f"devflow://pair?v=1&c={pairing.code}&r={relay}"
        return {
            "code": in_groups(pairing.code),
            "qr": qr_svg(link).decode(),
            "seconds_left": pairing.seconds_left(),
        }

    @app.delete("/api/mobile/pairing", status_code=204)
    async def stop_pairing() -> None:
        await call(mobile.stop_pairing)

    @app.patch("/api/mobile/devices/{device_id}")
    async def change_device(device_id: str, body: DeviceChange) -> dict[str, Any]:
        changes = body.model_dump(exclude_none=True)
        return (await call(mobile.change, device_id, **changes)).public()

    @app.delete("/api/mobile/devices/{device_id}", status_code=204)
    async def remove_device(device_id: str) -> None:
        """Its key is deleted here, and the phone is told to forget it."""
        await call(mobile.remove, device_id)

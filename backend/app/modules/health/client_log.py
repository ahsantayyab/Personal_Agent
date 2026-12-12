"""The app window reports voice problems (error codes only, never what was said) to the server
log, so a mic that stopped working can be diagnosed from data/logs/alexa.log."""

import logging
import re

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

logger = logging.getLogger("alexa.client")
router = APIRouter(tags=["health"])

_SAFE = re.compile(r"[^\w .:,/()=+-]")


class ClientEvent(BaseModel):
    event: str = Field(max_length=40)
    detail: str = Field(default="", max_length=200)


@router.post("/client-log", status_code=204)
def client_log(body: ClientEvent) -> Response:
    logger.info("%s %s", _SAFE.sub("", body.event), _SAFE.sub("", body.detail))
    return Response(status_code=204)

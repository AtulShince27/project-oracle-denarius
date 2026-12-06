"""Liveness for the API's health check and for docker-compose."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from quant import __name__ as package_name
from quant.constants.http import Routes

router = APIRouter()


class Health(BaseModel):
    status: Literal["ok"]
    service: str


@router.get(Routes.HEALTH, response_model=Health)
async def health() -> Health:
    return Health(status="ok", service=package_name)

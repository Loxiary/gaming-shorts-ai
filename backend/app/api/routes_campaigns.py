from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.analysis.llm import StructuredLLM
from app.api.deps import get_session, get_settings_dep
from app.campaigns.brief import MAX_PDF_BYTES
from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.campaigns import CampaignCreate, CampaignOut, CampaignUpdate
from app.services import campaigns as svc

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


async def _body(request: Request, expected: tuple[str, ...], limit: int) -> bytes:
    """Fichier envoyé tel quel. Le type exigé empêche un envoi depuis une autre page web."""
    if (request.headers.get("content-type") or "").split(";")[0] not in expected:
        raise AppError(f"Type de fichier attendu : {', '.join(expected)}.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise AppError("Fichier trop volumineux.")
    if not data:
        raise AppError("Fichier vide.")
    return bytes(data)


async def pdf_body(request: Request) -> bytes:
    return await _body(request, ("application/pdf",), MAX_PDF_BYTES)


async def image_body(request: Request) -> bytes:
    return await _body(request, ("image/png", "image/jpeg", "image/webp"), svc.MAX_IMAGE_BYTES)


@router.get("", response_model=list[CampaignOut])
def list_campaigns(session: SessionDep) -> list[CampaignOut]:
    return [svc.to_out(c) for c in svc.list_all(session)]


@router.post("", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(data: CampaignCreate, session: SessionDep) -> CampaignOut:
    """Fiche vide, à remplir à la main."""
    return svc.to_out(svc.create_manual(session, data.name))


@router.post("/pdf", response_model=CampaignOut, status_code=status.HTTP_202_ACCEPTED)
def upload_brief(
    request: Request,
    tasks: BackgroundTasks,
    session: SessionDep,
    settings: SettingsDep,
    data: Annotated[bytes, Depends(pdf_body)],
    file_name: Annotated[str, Query(min_length=1, max_length=300)],
) -> CampaignOut:
    """Dépose un brief : sa lecture par l'IA continue en arrière-plan."""
    campaign, start = svc.create_from_pdf(session, settings, data, file_name)
    if start:
        llm = getattr(request.app.state, "brief_llm", None) or StructuredLLM(settings)
        tasks.add_task(svc.extract, request.app.state.session_factory, settings, llm, campaign.id)
    return svc.to_out(campaign)


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: str, session: SessionDep) -> CampaignOut:
    return svc.to_out(svc.get(session, campaign_id))


@router.put("/{campaign_id}", response_model=CampaignOut)
def save_campaign(campaign_id: str, data: CampaignUpdate, session: SessionDep) -> CampaignOut:
    return svc.to_out(svc.save(session, campaign_id, data))


@router.put("/{campaign_id}/assets/{kind}", response_model=CampaignOut)
def upload_asset(
    campaign_id: str,
    kind: str,
    session: SessionDep,
    settings: SettingsDep,
    data: Annotated[bytes, Depends(image_body)],
) -> CampaignOut:
    return svc.to_out(svc.set_asset(session, settings, campaign_id, kind, data))


@router.get("/{campaign_id}/assets/{kind}", response_class=FileResponse)
def get_asset(
    campaign_id: str, kind: str, session: SessionDep, settings: SettingsDep
) -> FileResponse:
    path = svc.asset_path(session, settings, campaign_id, kind)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campaign(
    campaign_id: str,
    session: SessionDep,
    settings: SettingsDep,
    confirm: Annotated[bool, Query(description="Doit valoir true")] = False,
) -> Response:
    if not confirm:
        raise AppError("Suppression non confirmée : ajouter ?confirm=true.")
    svc.delete(session, settings, campaign_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

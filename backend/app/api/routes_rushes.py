from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_session, get_settings_dep
from app.core.config import Settings
from app.schemas.render import RenderOut
from app.schemas.rushes import HookRemake, RushCreate, RushFolder, RushResult, RushScan
from app.services import rushes as svc
from app.services.renders import render_to_out

router = APIRouter(prefix="/api", tags=["rushes"])
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


@router.post("/rushes/scan", response_model=RushFolder)
def scan_folder(data: RushScan, session: SessionDep) -> RushFolder:
    """Liste les vidéos d'un dossier local et de ses sous-dossiers (aucune copie)."""
    return svc.scan(session, data.folder)


@router.post("/rushes/shorts", response_model=list[RushResult])
def create_shorts(data: RushCreate, session: SessionDep) -> list[RushResult]:
    """Importe les rushes choisis et lance leur montage « accroche simple »."""
    return svc.create_shorts(session, data)


@router.post(
    "/renders/{render_id}/hook", response_model=RenderOut, status_code=status.HTTP_201_CREATED
)
def change_hook(
    render_id: str, data: HookRemake, session: SessionDep, settings: SettingsDep
) -> RenderOut:
    """Refait le short avec un autre texte (même montage, aucun appel à l'IA)."""
    return render_to_out(
        session, settings, svc.remake(session, render_id, data.hook_text, data.music)
    )

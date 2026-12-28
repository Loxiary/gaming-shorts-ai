"""Campagnes : création depuis un PDF ou à la main, validation, images de la marque."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from io import BytesIO
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.campaigns.brief import (
    MAX_PDF_BYTES,
    SYSTEM,
    Brief,
    BriefError,
    BriefLLM,
    Link,
    read_pdf,
    to_brief,
    user_content,
)
from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import ApiUsage, Campaign
from app.schemas.campaigns import CampaignOut, CampaignUpdate, LinkOut
from app.services import budget
from app.workers.errors import StepError

logger = logging.getLogger(__name__)

ASSETS = {"logo": "logo_path", "end_card": "end_card_path"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def get(session: Session, campaign_id: str) -> Campaign:
    c = session.get(Campaign, campaign_id)
    if c is None:
        raise NotFoundError("Campagne introuvable.")
    return c


def list_all(session: Session) -> list[Campaign]:
    return list(session.scalars(select(Campaign).order_by(Campaign.created_at.desc())))


def _folder(settings: Settings, campaign_id: str) -> Path:
    return settings.subdir("campaigns") / campaign_id


def _brief(c: Campaign) -> Brief:
    return Brief.model_validate_json(c.brief_json)


def missing(c: Campaign, brief: Brief) -> list[str]:
    out = []
    if not brief.product_name:
        out.append("Nom du produit ou du jeu.")
    if not brief.cta:
        out.append("Appel à l'action.")
    if brief.logo_required and not c.logo_path:
        out.append("Image du logo, exigée par le brief.")
    if brief.end_card_seconds > 0 and not c.end_card_path:
        out.append("Image de l'écran de fin, exigée par le brief.")
    return out


def to_out(c: Campaign) -> CampaignOut:
    brief = _brief(c)
    return CampaignOut(
        id=c.id,
        name=c.name,
        status=c.status,
        error_message=c.error_message,
        file_name=c.file_name,
        brief=brief,
        links=[LinkOut(**x) for x in json.loads(c.links_json)],
        has_logo=bool(c.logo_path),
        has_end_card=bool(c.end_card_path),
        missing=missing(c, brief) if c.status in ("draft", "validated") else [],
        cost_usd=round(c.cost_usd, 4),
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


# --------------------------------------------------------------------------- création


def create_manual(session: Session, name: str) -> Campaign:
    c = Campaign(name=name.strip(), brief_json=Brief().model_dump_json())
    session.add(c)
    session.commit()
    return c


def create_from_pdf(
    session: Session, settings: Settings, data: bytes, file_name: str
) -> tuple[Campaign, bool]:
    """(campagne, analyse à lancer). Un brief déjà connu est rendu tel quel, sans nouveau coût."""
    if len(data) > MAX_PDF_BYTES:
        raise AppError(f"PDF trop volumineux ({MAX_PDF_BYTES // 1024 // 1024} Mo au plus).")
    try:
        read_pdf(data)  # refus immédiat d'un fichier inutilisable, avant toute dépense
    except BriefError as exc:
        raise AppError(str(exc)) from exc
    digest = hashlib.sha256(data).hexdigest()
    existing = session.scalar(select(Campaign).where(Campaign.file_hash == digest))
    if existing is not None:
        retry = existing.status == "failed"
        if retry:
            existing.status, existing.error_message = "extracting", None
            session.commit()
        return existing, retry
    name = Path(file_name).stem.strip()[:200] or "Campagne"
    c = Campaign(
        name=name,
        status="extracting",
        file_name=Path(file_name).name[:300],
        file_hash=digest,
        brief_json=Brief().model_dump_json(),
    )
    session.add(c)
    session.commit()
    folder = _folder(settings, c.id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "brief.pdf").write_bytes(data)
    return c, True


def extract(factory: sessionmaker[Session], settings: Settings, llm: Any, campaign_id: str) -> None:
    """Un seul appel à l'IA (deux au plus si la réponse est invalide), hors de la requête HTTP."""

    def check(estimate: float) -> None:
        with factory() as s:
            budget.check_budget(s, settings, estimate)

    def record(result: Any) -> None:
        u = result.usage
        cost = budget.cost_usd(
            settings,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            cache_read_tokens=u.cache_read_tokens,
            cache_write_tokens=u.cache_write_tokens,
        )
        with factory() as s:
            s.add(
                ApiUsage(
                    provider="anthropic",
                    model=result.model,
                    purpose="campaign_brief",
                    input_tokens=u.input_tokens,
                    output_tokens=u.output_tokens,
                    cache_read_tokens=u.cache_read_tokens,
                    cache_write_tokens=u.cache_write_tokens,
                    cost_usd=round(cost, 6),
                    status=result.status,
                    request_id=result.request_id,
                    detail=result.error,
                )
            )
            if c := s.get(Campaign, campaign_id):
                c.cost_usd += cost
            s.commit()

    try:
        pages, links = read_pdf((_folder(settings, campaign_id) / "brief.pdf").read_bytes())
        if not llm.configured:
            raise StepError("Clé API absente : créez la fiche à la main ou ajoutez la clé.")
        result = llm.call(
            system=SYSTEM,
            content=user_content(pages, links),
            schema=BriefLLM,
            budget_check=check,
            record=record,
            validate=lambda p: to_brief(p, pages, links) and None,
            max_tokens=12000,
        )
        if result.status != "ok" or result.parsed is None:
            raise StepError(result.error or "Réponse de l'IA inutilisable.")
        brief, private = to_brief(result.parsed, pages, links)
        with factory() as s:
            c = s.get(Campaign, campaign_id)
            if c is None:  # supprimée pendant l'analyse
                return
            c.name = result.parsed.campaign_name.strip()[:200] or c.name
            c.brief_json = brief.model_dump_json()
            c.links_json = _links_json(links, private)
            c.status = "draft"
            s.commit()
    except Exception as exc:  # noqa: BLE001 - tâche de fond : l'erreur est montrée dans la fiche
        expected = isinstance(exc, StepError | BriefError | budget.BudgetExceeded | OSError)
        if not expected:
            logger.exception("Lecture du brief échouée")
        with factory() as s:
            if c := s.get(Campaign, campaign_id):
                c.status = "failed"
                c.error_message = str(exc) if expected else "Erreur interne (voir api.log)."
                s.commit()


def _links_json(links: list[Link], private: set[str]) -> str:
    rows = [{**x.model_dump(), "private": x.id in private} for x in links]
    return json.dumps(rows, ensure_ascii=False)


def reset_interrupted(session: Session) -> None:
    """Au démarrage de l'API : une analyse coupée par un arrêt ne reste pas « en cours »."""
    session.execute(
        update(Campaign)
        .where(Campaign.status == "extracting")
        .values(status="failed", error_message="Lecture interrompue : déposez à nouveau le PDF.")
    )
    session.commit()


# --------------------------------------------------------------------------- modification


def save(session: Session, campaign_id: str, data: CampaignUpdate) -> Campaign:
    c = get(session, campaign_id)
    if c.status == "extracting":
        raise ConflictError("La lecture du brief est en cours.")
    links = json.loads(c.links_json)
    for link in links:
        link["private"] = link["id"] in data.private_links
    private = {x["url"] for x in links if x["private"]}
    if data.brief.youtube_link in private:
        raise AppError("Le lien YouTube est marqué comme privé : il ne peut pas être publié.")
    if data.validated and not (data.brief.product_name and data.brief.cta):
        raise AppError("Renseignez le nom du produit et l'appel à l'action avant de valider.")
    c.name = data.name.strip()
    c.brief_json = data.brief.model_dump_json()
    c.links_json = json.dumps(links, ensure_ascii=False)
    c.status = "validated" if data.validated else "draft"
    c.error_message = None
    session.commit()
    return c


def set_asset(
    session: Session, settings: Settings, campaign_id: str, kind: str, data: bytes
) -> Campaign:
    """Image de la marque, réenregistrée en PNG (contenu réellement décodé, jamais copié)."""
    from PIL import Image, UnidentifiedImageError

    c = get(session, campaign_id)
    if kind not in ASSETS:
        raise NotFoundError("Type d'image inconnu.")
    if len(data) > MAX_IMAGE_BYTES:
        raise AppError("Image trop volumineuse (10 Mo au plus).")
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > 40_000_000:
                raise AppError("Image trop grande.")
            clean = image.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError("Image illisible : utilisez un fichier PNG, JPEG ou WebP.") from exc
    folder = _folder(settings, c.id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}.png"
    clean.save(path)
    setattr(c, ASSETS[kind], settings.to_relative(path))
    session.commit()
    return c


def asset_path(session: Session, settings: Settings, campaign_id: str, kind: str) -> Path:
    c = get(session, campaign_id)
    relative = getattr(c, ASSETS[kind]) if kind in ASSETS else None
    if not relative or not settings.resolve_data_path(relative).is_file():
        raise NotFoundError("Image absente.")
    return settings.resolve_data_path(relative)


def delete(session: Session, settings: Settings, campaign_id: str) -> None:
    """Supprime la fiche, la copie du PDF et les images. Les shorts déjà créés sont conservés."""
    c = get(session, campaign_id)
    folder = _folder(settings, c.id)
    if folder.resolve().parent == settings.subdir("campaigns").resolve() and folder.is_dir():
        shutil.rmtree(folder)
    session.delete(c)
    session.commit()


def for_short(session: Session, campaign_id: str) -> dict[str, Any]:
    """Copie figée de la fiche, enregistrée avec le short."""
    c = get(session, campaign_id)
    if c.status != "validated":
        raise AppError("Validez la fiche de cette campagne avant de créer des shorts.")
    return {
        "id": c.id,
        "name": c.name,
        "brief": _brief(c).model_dump(),
        "logo_path": c.logo_path,
        "end_card_path": c.end_card_path,
        "private_urls": [x["url"] for x in json.loads(c.links_json) if x["private"]],
    }

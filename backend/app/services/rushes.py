"""Rushes locaux : lecture d'un dossier, import et montage « accroche simple ».

Un clic crée le projet (un par rush), la source et le job. Le fichier d'origine n'est jamais
modifié : le worker le copie dans les données de l'application.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import ClipRender, MusicTrack, Project, SourceMedia
from app.schemas.rushes import RushCreate, RushFile, RushFolder, RushResult
from app.services import campaigns as campaign_svc
from app.services.queue import enqueue_job

logger = logging.getLogger(__name__)

EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
MAX_FILES = 1000
STYLE = "hook"
_EDGE = 1024 * 1024


def _folder(raw: str) -> Path:
    path = Path(raw.strip().strip('"'))
    if not path.is_absolute():
        raise AppError("Indiquez le chemin complet du dossier (ex. C:\\Vidéos\\Rushes).")
    if not path.is_dir():
        raise NotFoundError(f"Dossier introuvable : {path}")
    return path.resolve()


def fingerprint(path: Path) -> str:
    """Empreinte rapide (taille, premier et dernier Mo) : reconnaît un rush déjà importé, même
    renommé, sans relire des centaines de Mo."""
    size = path.stat().st_size
    digest = hashlib.sha256(str(size).encode())
    with path.open("rb") as f:
        digest.update(f.read(_EDGE))
        if size > _EDGE:
            f.seek(max(size - _EDGE, _EDGE))
            digest.update(f.read(_EDGE))
    return digest.hexdigest()


def scan(session: Session, raw: str) -> RushFolder:
    root = _folder(raw)
    known = {
        json.loads(meta or "{}").get("original_path"): pid
        for pid, meta in session.execute(
            select(SourceMedia.project_id, SourceMedia.metadata_json).where(
                SourceMedia.source_type == "local"
            )
        )
    }
    files: list[RushFile] = []
    truncated = False
    for folder, dirs, names in os.walk(root):  # ne suit pas les liens symboliques
        dirs.sort()
        for name in sorted(names):
            path = Path(folder) / name
            if path.suffix.lower() not in EXTENSIONS:
                continue
            if len(files) >= MAX_FILES:
                truncated = True
                break
            relative = path.relative_to(root)
            files.append(
                RushFile(
                    path=relative.as_posix(),
                    name=path.stem,
                    group=relative.parent.as_posix() if relative.parent != Path(".") else "",
                    size_bytes=path.stat().st_size,
                    project_id=known.get(str(path)),
                )
            )
        if truncated:
            break
    return RushFolder(folder=str(root), files=files, truncated=truncated)


def create_shorts(session: Session, data: RushCreate) -> list[RushResult]:
    root = _folder(data.folder)
    campaign = campaign_svc.for_short(session, data.campaign_id) if data.campaign_id else None
    if campaign:
        brief = campaign["brief"]
        data = data.model_copy(
            update={
                "game": brief["product_name"] or data.game,
                "cta": brief["cta"],
                "mention": brief["mention"],
                "hashtags": brief["hashtags"],
                "language": brief["language"],
                "max_seconds": min(data.max_seconds, brief["max_seconds"]),
            }
        )
    check_music(session, data.music)
    results: list[RushResult] = []
    for raw in dict.fromkeys(data.files):
        path = (root / raw).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() not in EXTENSIONS:
            results.append(RushResult(path=raw, status="rejected", message="Fichier refusé."))
            continue
        if not path.is_file():
            results.append(RushResult(path=raw, status="rejected", message="Fichier introuvable."))
            continue
        try:
            project = _project_for(session, path, data)
            render = _enqueue(session, project.id, data, campaign)
        except ConflictError as exc:
            session.rollback()
            results.append(RushResult(path=raw, status="rejected", message=exc.message))
            continue
        results.append(
            RushResult(path=raw, status="created", project_id=project.id, render_id=render.id)
        )
    return results


def check_music(session: Session, choice: str) -> None:
    if choice in {"auto", "none"}:
        return
    track = session.get(MusicTrack, choice)
    if track is None:
        raise NotFoundError("Morceau introuvable dans la bibliothèque musicale.")
    if not track.usable:
        raise AppError("Renseignez la licence de ce morceau et confirmez-la (page Musique).")


def _project_for(session: Session, path: Path, data: RushCreate) -> Project:
    """Un rush déjà importé réutilise son projet : on ajoute simplement un nouveau montage."""
    key = fingerprint(path)
    source = session.scalar(
        select(SourceMedia).where(
            SourceMedia.source_type == "local", SourceMedia.external_id == key
        )
    )
    if source is not None:
        project = session.get(Project, source.project_id)
        assert project is not None
        source.metadata_json = json.dumps({"original_path": str(path)}, ensure_ascii=False)
        session.commit()
        return project
    project = Project(name=path.stem[:200], game=data.game, description=None, is_test=False)
    project.source = SourceMedia(
        source_type="local",
        url="",
        external_id=key,
        title=path.stem[:500],
        rights_status=data.rights_status,
        rights_note=data.rights_note,
        metadata_json=json.dumps({"original_path": str(path)}, ensure_ascii=False),
    )
    session.add(project)
    session.commit()
    return project


def _enqueue(
    session: Session, project_id: str, data: RushCreate, campaign: dict | None
) -> ClipRender:
    profile = {
        "name": "Accroche simple",
        "style": STYLE,
        "output_language": data.language,
        "cta": data.cta.strip(),
        "mention": data.mention.strip(),
        "hashtags": data.hashtags,
        "max_seconds": data.max_seconds,
        "progress_bar": data.progress_bar,
        "music": data.music,
        "campaign": campaign,  # copie : un changement ultérieur de la fiche ne la modifie pas
        "music_style": data.music_style.strip(),
        "game_under_db": data.game_under_db,
    }
    return _create(session, project_id, profile, data.language)


def _create(session: Session, project_id: str, profile: dict, language: str | None) -> ClipRender:
    job = enqueue_job(session, project_id, "hook_short", internal=True)
    render = ClipRender(
        project_id=project_id,
        job_id=job.id,
        start_seconds=0.0,
        end_seconds=0.0,  # connue après le plan
        audience_language=language,
        profile_snapshot_json=json.dumps(profile, ensure_ascii=False),
    )
    session.add(render)
    session.commit()
    logger.info("Accroche demandée", extra={"project_id": project_id, "job_id": job.id})
    return render


def remake(
    session: Session, render_id: str, hook_text: str, music: str | None = None
) -> ClipRender:
    """Même montage, autre texte ou autre musique : le plan est repris, l'IA n'est pas rappelée."""
    base = session.get(ClipRender, render_id)
    if base is None:
        raise NotFoundError(f"Rendu introuvable : {render_id}")
    profile = json.loads(base.profile_snapshot_json)
    if profile.get("style") != STYLE or not base.plan_json:
        raise AppError("Seul un short « accroche simple » terminé peut recevoir un autre texte.")
    if music is not None:
        check_music(session, music)
        profile["music"] = music
    plan = json.loads(base.plan_json)
    if hook_text != plan["hook_text"]:
        plan["hook_text"] = hook_text
        plan["hook_reason"] = "Texte écrit par vous."
    plan["warnings"] = [
        w
        for w in plan["warnings"]
        if not w.startswith(("Texte repris", "Musique :", "Rush sans son"))
    ]
    render = _create(session, base.project_id, profile, base.audience_language)
    render.plan_json = json.dumps(plan, ensure_ascii=False)
    render.plan_engine = base.plan_engine
    render.end_seconds = base.end_seconds
    session.commit()
    return render

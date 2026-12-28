"""Étapes du job ``hook_short`` : un rush local devient un short « accroche simple ».

Parcours court : ni transcription, ni détection de facecam, ni séparation audio, inutiles pour
un rush de jeu de quelques secondes. Le rendu produit est un ``ClipRender`` ordinaire : contrôle
qualité, rapport de risques et export confirmé sont ceux des autres shorts.
"""

from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import select

from app.campaigns.brief import Brief
from app.campaigns.compliance import evaluate
from app.models import ClipRender, MusicTrack, Project
from app.render import hook_plan as hp
from app.render.ffmpeg_render import quality_check
from app.render.hook_render import (
    add_logo,
    add_music,
    draw_end_card,
    draw_hook,
    is_vertical,
    mix_audio,
    opening_luma,
    read_qr,
    render_hook,
)
from app.services import budget
from app.services.publication import PLATFORM_MUSIC_NOTE
from app.workers.context import StepContext
from app.workers.errors import StepError
from app.workers.pipeline import ingest
from app.workers.pipeline.render import (
    _budget,
    _llm,
    _recorder,
    _render,
    _source,
    _workdir,
    building_risk_report,
)
from app.workers.pipeline.render_audio import _music_credit

FRAME_WIDTH = 640
PAYOFF_WIDTH = 480  # second regard : images plus petites, donc moins chères
MIN_CARD_SECONDS = 3.0  # le temps de sortir son téléphone et de scanner
COPY_CHUNK = 8 * 1024 * 1024


# --------------------------------------------------------------------------- 1. import


def importing_rush(ctx: StepContext) -> dict[str, Any]:
    """Copie le fichier d'origine (jamais modifié) dans les données, puis l'analyse."""
    with ctx.session_factory() as s:
        source = ingest._source(ctx, s)
        existing, meta = source.media_path, json.loads(source.metadata_json or "{}")
    if existing and ctx.settings.resolve_data_path(existing).is_file():
        return {"media_path": existing, "reused": True}

    original = Path(meta.get("original_path", ""))
    if not original.is_file():
        raise StepError(f"Fichier d'origine introuvable : {original}")
    size = original.stat().st_size
    free = shutil.disk_usage(ctx.settings.data_dir).free
    if free < size + int(ctx.settings.min_free_disk_gb * 1e9):
        raise StepError(f"Espace disque insuffisant sur {ctx.settings.data_dir}.")
    dest = ctx.settings.subdir("sources") / ctx.project_id / f"source{original.suffix.lower()}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    done = 0
    try:
        with original.open("rb") as src, tmp.open("wb") as out:
            while chunk := src.read(COPY_CHUNK):
                ctx.check_cancel()
                out.write(chunk)
                done += len(chunk)
                ctx.report_progress(done / size, f"{done / 1e6:.0f} / {size / 1e6:.0f} Mo")
        probe = ctx.adapters.media.probe(tmp)
        if not probe.has_video or probe.duration_seconds <= 0 or not probe.width:
            raise StepError("Ce fichier n'est pas une vidéo lisible.")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)

    with ctx.session_factory() as s:
        source = ingest._source(ctx, s)
        source.media_path = ctx.settings.to_relative(dest)
        source.media_size_bytes = size
        source.width, source.height, source.fps = probe.width, probe.height, probe.fps
        source.video_codec, source.audio_codec = probe.video_codec, probe.audio_codec
        source.has_audio = probe.has_audio
        source.duration_seconds = probe.duration_seconds
        source.probe_json = json.dumps(probe.raw, ensure_ascii=False)
        s.commit()
    return {"media_path": ctx.settings.to_relative(dest), "size_bytes": size}


# --------------------------------------------------------------------------- 2. plan


def loud_moments(audio: np.ndarray, sr: int, limit: int = 6) -> list[float]:
    """Instants les plus sonores (fenêtres de 0,25 s, espacées d'au moins 0,8 s)."""
    step = sr // 4
    mono = audio.mean(axis=0)
    n = len(mono) // step
    if n == 0:
        return []
    rms = np.sqrt((mono[: n * step].reshape(n, step) ** 2).mean(axis=1))
    picked: list[float] = []
    for i in np.argsort(rms)[::-1]:
        t = float(i) * 0.25
        if rms[i] > 1e-4 and all(abs(t - p) >= 0.8 for p in picked):
            picked.append(t)
        if len(picked) == limit:
            break
    return sorted(picked)


def _asset(ctx: StepContext, profile: dict[str, Any], key: str) -> Path | None:
    relative = (profile.get("campaign") or {}).get(key)
    path = ctx.settings.resolve_data_path(relative) if relative else None
    return path if path and path.is_file() else None


def _card_seconds(ctx: StepContext, profile: dict[str, Any]) -> float:
    if _asset(ctx, profile, "end_card_path") is None:
        return 0.0
    return max(float(profile["campaign"]["brief"]["end_card_seconds"]), MIN_CARD_SECONDS)


def _used_hooks(ctx: StepContext, render_id: str, limit: int = 12) -> list[str]:
    """Dernières accroches de ce style, pour ne pas publier plusieurs fois la même."""
    with ctx.session_factory() as s:
        plans = s.scalars(
            select(ClipRender.plan_json)
            .where(
                ClipRender.id != render_id,
                ClipRender.plan_json.is_not(None),
                ClipRender.profile_snapshot_json.contains('"style": "hook"'),
            )
            .order_by(ClipRender.created_at.desc())
            .limit(limit * 2)
        )
        return list(dict.fromkeys(json.loads(p)["hook_text"] for p in plans if p))[:limit]


def planning_hook(ctx: StepContext) -> dict[str, Any]:
    with ctx.session_factory() as s:
        r = _render(ctx, s)
        if r.plan_json:  # nouveau texte sur un montage existant : rien à redemander à l'IA
            return {"reused": True, "engine": r.plan_engine}
        profile = json.loads(r.profile_snapshot_json)
        source = _source(ctx, s)
        path = ctx.settings.resolve_data_path(source.media_path or "")
        rush, has_audio = float(source.duration_seconds or 0), bool(source.has_audio)
        file_name = source.title or path.stem
        render_id = r.id
        project = s.get(Project, ctx.project_id)
        game = project.game if project else None
    card_seconds = _card_seconds(ctx, profile)
    max_seconds = max(
        float(profile.get("max_seconds", hp.MAX_SECONDS)) - card_seconds, hp.MIN_SECONDS
    )
    campaign = (profile.get("campaign") or {}).get("brief")
    custom = (profile.get("hook_text") or "").strip()

    plan: hp.HookPlan | None = None
    engine, note = "fallback", None
    llm = _llm(ctx)
    if llm is None:
        note = "IA indisponible (clé absente ou API désactivée) : montage sans IA."
    else:
        frames = _frames(ctx, path, hp.frame_times(rush), _workdir(ctx, render_id) / "frames")
        peaks: list[float] = []
        if has_audio:
            from app.audio.mix import read_audio

            peaks = loud_moments(read_audio(path, sr=8000, channels=1), 8000)
        ctx.report_progress(0.4, "L'IA regarde le rush et écrit l'accroche…")

        def check(p: hp.HookPlanLLM) -> hp.HookPlan:
            return hp.validate_plan(p, rush=rush, max_seconds=max_seconds, file_name=file_name)

        try:
            result = llm.call(
                system=hp.system_prompt(
                    profile.get("output_language", "en"),
                    max_seconds,
                    profile.get("music_style", ""),
                ),
                content=hp.user_content(
                    file_name=file_name,
                    game=game,
                    rush=rush,
                    frames=frames,
                    peaks=peaks,
                    campaign=campaign,
                    used_hooks=_used_hooks(ctx, render_id),
                ),
                schema=hp.HookPlanLLM,
                budget_check=_budget(ctx),
                record=_recorder(ctx, "hook_plan", images=len(frames)),
                validate=lambda p: check(p) and None,
                max_tokens=6000,
            )
            if result.status == "ok" and result.parsed is not None:
                plan, engine = check(result.parsed), "llm"
                _refine_payoff(ctx, llm, plan, path, rush, _workdir(ctx, render_id) / "payoff")
            else:
                note = f"Plan IA indisponible ({result.error}) : montage sans IA."
        except budget.BudgetExceeded as exc:
            note = f"{exc} Montage sans IA."
        except StepError as exc:  # clé refusée, crédit épuisé, réseau : le rush reste montable
            note = f"{exc} Montage sans IA."
    if plan is None:
        plan = hp.fallback_plan(rush=rush, max_seconds=max_seconds, file_name=file_name)
    if note:
        plan.warnings.append(note)
    if custom:
        plan.hook_text = custom
        plan.warnings = [w for w in plan.warnings if not w.startswith("Texte repris")]
    plan.cta_text = profile.get("cta") or ""
    _brighten_opening(plan, path)

    with ctx.session_factory() as s:
        r = _render(ctx, s)
        r.plan_json = plan.model_dump_json()
        r.plan_engine = engine
        r.start_seconds, r.end_seconds = 0.0, round(plan.duration + card_seconds, 3)
        s.commit()
    return {"engine": engine, "hook": plan.hook_text, "segments": len(plan.segments)}


def _brighten_opening(plan: hp.HookPlan, path: Path) -> None:
    """La première image compte le plus : évite d'ouvrir sur un fondu ou un écran sombre."""
    first = plan.segments[0]
    shift = hp.lively_start(opening_luma(path, first.start, min(first.duration, 3.0), 0.1), 0.1)
    room = min(first.end - first.start - hp.MIN_SEGMENT, plan.duration - hp.MIN_SECONDS)
    if 0 < shift <= room:
        first.start = round(first.start + shift, 3)


def _refine_payoff(
    ctx: StepContext, llm: Any, plan: hp.HookPlan, path: Path, rush: float, folder: Path
) -> None:
    """Cale la chute à environ 0,1 s près. En cas d'échec, l'instant du plan est conservé."""
    if not plan.payoff_event:
        return
    ctx.report_progress(0.85, "Recherche de l'instant exact de la chute…")
    frames = _frames(ctx, path, hp.payoff_times(plan.payoff_t, rush), folder, PAYOFF_WIDTH)
    content: list[dict[str, Any]] = [{"type": "text", "text": f"Event: {plan.payoff_event}"}]
    for i, (_, image) in enumerate(frames, start=1):
        content.append({"type": "text", "text": f"Frame {i}:"})
        content.append(hp.image_block(image))
    try:
        result = llm.call(
            system=hp.PAYOFF_PROMPT,
            content=content,
            schema=hp.PayoffLLM,
            budget_check=_budget(ctx),
            record=_recorder(ctx, "hook_payoff", images=len(frames)),
            max_tokens=2000,
        )
    except (budget.BudgetExceeded, StepError):
        return
    index = result.parsed.first_frame if result.status == "ok" and result.parsed else 0
    if 1 < index <= len(frames):
        exact = frames[index - 1][0]
        if any(s.start <= exact <= s.end for s in plan.segments):
            plan.payoff_t = exact


def _frames(
    ctx: StepContext, path: Path, times: list[float], folder: Path, width: int = FRAME_WIDTH
) -> list[tuple[float, Path]]:
    jobs = [(t, folder / f"{i:02d}.jpg") for i, t in enumerate(times)]
    ctx.report_progress(0.1, f"Extraction de {len(jobs)} images…")
    # Trois extractions à la fois : assez pour gagner du temps sans saturer le processeur.
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda j: ctx.adapters.media.extract_frame(path, j[0], j[1], width), jobs))
    ctx.check_cancel()
    return jobs


# --------------------------------------------------------------------------- 3. rendu


def rendering_hook(ctx: StepContext) -> dict[str, Any]:
    with ctx.session_factory() as s:
        r = _render(ctx, s)
        profile = json.loads(r.profile_snapshot_json)
        plan = hp.HookPlan.model_validate_json(r.plan_json or "{}")
        source = _source(ctx, s)
        path = ctx.settings.resolve_data_path(source.media_path or "")
        width, height, fps = source.width or 0, source.height or 0, source.fps
        has_audio, render_id = bool(source.has_audio), r.id
    workdir = _workdir(ctx, render_id)
    text = draw_hook(plan.hook_text, workdir / "hook.png", vertical=is_vertical(width, height))
    vertical = is_vertical(width, height)
    logo, card = _asset(ctx, profile, "logo_path"), _asset(ctx, profile, "end_card_path")
    card_seconds = _card_seconds(ctx, profile)
    if logo:
        add_logo(workdir / "hook.png", logo, vertical=vertical)
    if card:
        draw_end_card(card, workdir / "card.png", vertical=vertical)
    audio = mix_audio(path, plan.segments, workdir, has_audio=has_audio)
    music = _add_music(ctx, profile, plan, workdir, render_id, float(audio["gain_db"] or 0))
    gain_db = float((music["mix"] if music["mix"] else audio)["gain_db"] or 0)
    out, encoder = render_hook(
        source=path,
        workdir=workdir,
        segments=plan.segments,
        src_w=width,
        src_h=height,
        src_fps=fps,
        gain_db=gain_db,
        progress=bool(profile.get("progress_bar", True)),
        x264_preset=ctx.settings.render_x264_preset,
        on_progress=ctx.report_progress,
        check_cancel=ctx.check_cancel,
        card_seconds=card_seconds,
    )
    with ctx.session_factory() as s:
        r = _render(ctx, s)
        if not has_audio and not music["mix"]:
            plan.warnings.append("Rush sans son : ajoutez une musique au moment de publier.")
        if music["note"]:
            plan.warnings.append(f"Musique : {music['note']}")
        r.plan_json = plan.model_dump_json()
        r.credits_json = json.dumps(music["credits"], ensure_ascii=False)
        r.audio_report_json = json.dumps(_audio_report(profile, music), ensure_ascii=False)
        r.output_path = ctx.settings.to_relative(out)
        r.output_size_bytes = out.stat().st_size
        s.commit()
    return {
        "encoder": encoder,
        "text_box": text,
        "audio": audio,
        "music": music["mix"],
        "size_bytes": out.stat().st_size,
    }


def _add_music(
    ctx: StepContext,
    profile: dict[str, Any],
    plan: hp.HookPlan,
    workdir: Path,
    render_id: str,
    game_gain_db: float,
) -> dict[str, Any]:
    """Morceau choisi, ou tiré de la bibliothèque : uniquement une licence confirmée."""
    choice = profile.get("music", "none")
    result: dict[str, Any] = {"mix": None, "track": None, "credits": [], "note": None}
    if choice == "none":
        return result
    with ctx.session_factory() as s:
        tracks = [
            t
            for t in s.scalars(select(MusicTrack).order_by(MusicTrack.id))
            if t.usable and ctx.settings.resolve_data_path(t.file_path).is_file()
        ]
        if choice != "auto":
            tracks = [t for t in tracks if t.id == choice]
        if not tracks:
            result["note"] = (
                "aucun morceau autorisé dans la bibliothèque (page Musique) : short sans musique."
            )
            return result
        track = tracks[int(render_id[:8], 16) % len(tracks)]  # varié d'un short à l'autre
        path = ctx.settings.resolve_data_path(track.file_path)
        result["track"] = {
            "title": track.title,
            "artist": track.artist,
            "license": track.license,
        }
        credit = _music_credit(track)
        if profile.get("output_language") != "fr":
            credit = credit.replace("Musique :", "Music:", 1).replace("« ", '"').replace(" »", '"')
        result["credits"] = [{"kind": "music", "text": credit}]
    ctx.report_progress(0.05, "Calage de la musique sur la chute…")
    try:
        result["mix"] = add_music(
            workdir,
            path,
            duration=plan.duration + _card_seconds(ctx, profile),
            payoff=hp.output_time(plan.segments, plan.payoff_t),
            game_gain_db=game_gain_db,
            game_under_db=float(profile.get("game_under_db", 9.0)),
        )
    except RuntimeError as exc:
        result.update(credits=[], track=None, note=f"morceau illisible ({exc}).")
    return result


def _audio_report(profile: dict[str, Any], music: dict[str, Any]) -> dict[str, Any]:
    added = music["mix"] is not None
    return {
        "source_music": {"mode": "off", "status": "disabled", "attenuated": False},
        "narration": {"mode": "off", "status": "disabled", "lines": []},
        "music": {
            "mode": "library",
            "status": "added" if added else "disabled",
            **(music["track"] or {}),
            **({"start": music["mix"]["start"], "drop": music["mix"]["drop"]} if added else {}),
        },
        "levels": {"game_db": -float(profile.get("game_under_db", 9.0)) if added else 0.0},
        "notes": [music["note"]] if music["note"] else [],
    }


# --------------------------------------------------------------------------- 4. contrôles


def checking_hook(ctx: StepContext) -> dict[str, Any]:
    with ctx.session_factory() as s:
        r = _render(ctx, s)
        out = ctx.settings.resolve_data_path(r.output_path or "")
        expected = r.end_seconds - r.start_seconds
        profile = json.loads(r.profile_snapshot_json)
    # La durée informe sans bloquer : un rush très court n'est jamais rallongé artificiellement.
    qc = quality_check(
        out,
        expected,
        min_seconds=hp.MIN_SECONDS,
        max_seconds=float(profile.get("max_seconds", hp.MAX_SECONDS)),
        duration_level="warning",
    )
    with ctx.session_factory() as s:
        r = _render(ctx, s)
        r.qc_json = json.dumps(qc, ensure_ascii=False)
        r.qc_passed = qc["passed"]
        s.commit()
    failed = [c["label"] for c in qc["checks"] if not c["ok"] and c["level"] == "critical"]
    if failed:
        raise StepError("Contrôle qualité échoué : " + " ; ".join(failed))
    return {"passed": True, **qc["measures"]}


def publishing_hook(ctx: StepContext) -> dict[str, Any]:
    with ctx.session_factory() as s:
        r = _render(ctx, s)
        plan = hp.HookPlan.model_validate_json(r.plan_json or "{}")
        profile = json.loads(r.profile_snapshot_json)
        credits = json.loads(r.credits_json) if r.credits_json else []
        pub = hp.build_publication(
            plan,
            profile,
            generated=r.plan_engine == "llm",
            credits=[c["text"] for c in credits],
        )
        pub["compliance"] = _compliance(ctx, r, pub)
        if plan.music and not credits:
            pub["music_suggestion"] = {**plan.music, "note": PLATFORM_MUSIC_NOTE}
        r.publication_json = json.dumps(pub, ensure_ascii=False)
        s.commit()
    return {"youtube_title": pub["youtube"]["title"]}


def _compliance(ctx: StepContext, r: Any, pub: dict[str, Any]) -> dict[str, Any] | None:
    """Contrôle du short produit face à la fiche de campagne (None sans campagne)."""
    profile = json.loads(r.profile_snapshot_json)
    campaign = profile.get("campaign")
    if not campaign:
        return None
    seconds = _card_seconds(ctx, profile)
    qr: bool | None = None
    card = _asset(ctx, profile, "end_card_path")
    expected = read_qr(card) if card else None
    if expected:
        video = ctx.settings.resolve_data_path(r.output_path or "")
        qr = read_qr(video, r.end_seconds - seconds / 2) == expected
    items = evaluate(
        Brief.model_validate(campaign["brief"]),
        pub,
        language=r.audience_language or "",
        logo=_asset(ctx, profile, "logo_path") is not None,
        end_card_seconds=seconds,
        qr=qr,
        private_urls=campaign["private_urls"],
    )
    return {"campaign": campaign["name"], "items": items}


HOOK_STEPS = {
    "importing_rush": importing_rush,
    "planning_hook": planning_hook,
    "rendering": rendering_hook,
    "quality_check": checking_hook,
    "building_risk_report": building_risk_report,
    "preparing_publication": publishing_hook,
}

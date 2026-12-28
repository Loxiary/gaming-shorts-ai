"""Rushes locaux et style « accroche simple » : lecture du dossier, plan, rendu, publication."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.media.ffmpeg import FfmpegTool
from app.adapters.registry import Adapters
from app.core.config import Settings
from app.render import hook_plan as hp
from app.render import hook_render as hr
from app.services.job_kinds import JOB_KINDS
from app.workers.errors import StepError
from app.workers.pipeline.hook import HOOK_STEPS, loud_moments
from app.workers.runner import Worker
from tests.fakes import FakeDownloader, FakeTranscriber, make_test_video, requires_ffmpeg


def _llm_plan(**changes) -> hp.HookPlanLLM:  # type: ignore[no-untyped-def]
    base = {
        "visible_text": ["[1 in 7,500,000,000]", "Candy King"],
        "what_happens": "Un œuf éclot.",
        "hook_text": "Name a rarer pull 😭",
        "hook_reason": "Défi.",
        "segments": [{"start": 0.5, "end": 8.5, "speed": 1.0, "focus_x": 0.5}],
        "payoff_t": 6.0,
        "payoff_event": "The dragon bursts out",
        "caption": "A 1 in 7.5 billion hatch.",
        "youtube_title": "The rarest hatch",
        "question": "Luck or skill?",
        "hashtags": ["#roblox", "dragon eggs", "#roblox"],
        "music_mood": "tense",
        "music_genre": "electronic",
        "music_tempo": "fast",
        "music_keywords": ["riser"],
        "music_why": "Monte avec la rareté.",
    }
    return hp.HookPlanLLM.model_validate({**base, **changes})


def _check(p: hp.HookPlanLLM, rush: float = 10.0, name: str = "Candy King") -> hp.HookPlan:
    return hp.validate_plan(p, rush=rush, max_seconds=60, file_name=name)


# --------------------------------------------------------------------------- plan


def test_plan_keeps_valid_text_and_cleans_hashtags() -> None:
    plan = _check(_llm_plan())
    assert plan.hook_text == "Name a rarer pull 😭"
    assert plan.hashtags == ["#roblox", "#dragoneggs"]
    assert plan.duration == pytest.approx(8.0)


@pytest.mark.parametrize("field", ["hook_text", "caption", "youtube_title", "question"])
def test_invented_numbers_are_rejected(field: str) -> None:
    with pytest.raises(ValueError, match="nombre absent"):
        _check(_llm_plan(**{field: "1 in 9 billion"}))


def test_numbers_are_compared_at_the_same_scale() -> None:
    assert hp.numbers_in("1 in 7.5 billion") == hp.numbers_in("1 in 7,500,000,000")
    assert not hp.unverified_numbers("1 in 25M", ["Venom Queen 1 in 25 million"])


@pytest.mark.parametrize(
    ("segments", "payoff", "message"),
    [
        ([(0, 5), (4, 9)], 8, "chevauchement"),
        ([(0, 0.3), (1, 9)], 8, "trop court"),
        ([(5, 9)], 2, "chute"),
        ([(0, 10)], 9.8, "trop près de la fin"),
        ([(20, 28)], 21, "hors du rush"),
        ([], 1, "passages attendus"),
    ],
)
def test_incoherent_segments_are_rejected(segments, payoff, message) -> None:  # type: ignore[no-untyped-def]
    items = [{"start": a, "end": b, "speed": 1, "focus_x": 0.5} for a, b in segments]
    with pytest.raises(ValueError, match=message):
        _check(_llm_plan(segments=items, payoff_t=payoff))


def test_payoff_stays_on_screen_and_framing_is_bounded() -> None:
    items = [{"start": 0, "end": 8.1, "speed": 9, "focus_x": 0.9}]
    # Trop court à vitesse 2 : la vitesse normale est rétablie, sans nouvel appel à l'IA.
    assert _check(_llm_plan(segments=items, payoff_t=8.0)).segments[0].speed == 1
    items[0]["speed"] = 1
    seg = _check(_llm_plan(segments=items, payoff_t=8.0)).segments[0]
    assert seg.end == 9.5  # chute + 1,5 s
    assert seg.focus_x == 0.6


def test_nearly_right_plans_are_repaired_without_paying_again() -> None:
    def plan(*bounds: tuple[float, float], payoff: float) -> hp.HookPlan:
        items = [{"start": a, "end": b, "speed": 1, "focus_x": 0.5} for a, b in bounds]
        return _check(_llm_plan(segments=items, payoff_t=payoff))

    assert plan((1, 7.9), payoff=5).segments[0].end == 8.0  # 6,9 s : fin prolongée
    late = plan((6, 10), payoff=8).segments[0]
    assert (late.start, late.end) == (3.0, 10)  # rush épuisé : début avancé
    assert plan((0, 4), (5, 9), payoff=2).payoff_t == 2  # l'action continue après la chute
    assert plan((0, 4), (5, 9), payoff=4.5).payoff_t == 5  # instant coupé au montage


def test_short_rush_is_never_stretched() -> None:
    items = [{"start": 0, "end": 4, "speed": 1, "focus_x": 0.5}]
    assert _check(_llm_plan(segments=items, payoff_t=3), rush=4.0).duration == 4.0


def test_fallback_uses_file_name_and_keeps_the_end_of_a_long_rush() -> None:
    plan = hp.fallback_plan(rush=90, max_seconds=60, file_name="Candy King 1 in 7.5 billion 2")
    assert plan.hook_text == "Candy King 1 in 7.5 billion"
    assert (plan.segments[0].start, plan.segments[0].end) == (30, 90)
    assert plan.warnings


def test_dark_opening_is_skipped() -> None:
    assert hp.lively_start([10, 12, 60, 100, 100, 100, 100], 0.1) == 0.3
    assert hp.lively_start([90, 100, 100, 100], 0.1) == 0.0
    assert hp.lively_start([5] * 20 + [100] * 30, 0.1) == 0.0  # trop loin : début conservé


def test_publication_always_contains_the_game_name_and_cta() -> None:
    pub = hp.build_publication(
        _check(_llm_plan()),
        {"mention": "Game name: X", "cta": "Play X on Roblox!", "hashtags": ["#ad"]},
        generated=True,
    )
    for text in (pub["tiktok"]["caption"], pub["instagram"]["caption"]):
        assert "Game name: X" in text and "Play X on Roblox!" in text
        assert text.endswith("#ad")
    assert "Game name: X" in pub["youtube"]["title"] and len(pub["youtube"]["title"]) <= 100
    assert pub["pinned_comment"] == "Play X on Roblox!"


# --------------------------------------------------------------------------- image et son


def test_text_stays_in_safe_area_and_too_long_text_is_refused(tmp_path: Path) -> None:
    box = hr.draw_hook("The guardian woke up the second I touched it 😭", tmp_path / "t.png",
                       vertical=False)  # fmt: skip
    assert box["left"] >= 60 and box["right"] <= 1020
    assert box["top"] >= 120 and box["bottom"] <= hr.BOX_TOP
    assert box["lines"] == 2
    with pytest.raises(StepError, match="trop long"):
        hr.draw_hook("W" * 60, tmp_path / "u.png", vertical=False)


def test_emoji_is_drawn_in_colour(tmp_path: Path) -> None:
    from PIL import Image

    hr.draw_hook("😭", tmp_path / "e.png", vertical=False)
    pixels = Image.open(tmp_path / "e.png").convert("RGBA").getcolors(1 << 24) or []
    assert any(a == 255 and max(r, g, b) - min(r, g, b) > 100 for _, (r, g, b, a) in pixels)


def test_composed_emojis_are_simplified() -> None:
    assert hr.simple_emojis("wait 🤷‍♂️ 👍🏽 🇫🇷") == "wait 🤷 👍"


def test_crop_is_centred_even_and_inside_the_source() -> None:
    assert hr.crop_box(2304, 1440, 1080, 1350, 0.5) == (1152, 1440, 576, 0)
    w, h, x, y = hr.crop_box(1921, 1081, 1080, 1350, 0.6)
    assert all(v % 2 == 0 for v in (w, h, x, y)) and x + w <= 1921
    assert hr.crop_box(1080, 1920, 1080, 1920, 0.6) == (1080, 1920, 0, 0)


def test_loud_moments_are_spaced() -> None:
    import numpy as np

    audio = np.zeros((1, 8000 * 5), dtype=np.float32)
    audio[0, 8000:8800] = 0.5
    audio[0, 24000:24800] = 0.9
    assert loud_moments(audio, 8000) == [1.0, 3.0]
    assert loud_moments(np.zeros((1, 8000)), 8000) == []


def test_job_kind_matches_pipeline() -> None:
    assert [s.name for s in JOB_KINDS["hook_short"].steps] == list(HOOK_STEPS)


# --------------------------------------------------------------------------- bout en bout


class _HookEditor:
    model, configured = "fake", True

    def __init__(self, plan: hp.HookPlanLLM | None = None, error: str | None = None) -> None:
        self.plan, self.error, self.calls = plan, error, 0
        self.content: list[dict] = []
        self.payoff_calls, self.first_frame = 0, 6

    def call(self, *, content, schema, budget_check, record, validate=None, **_):  # type: ignore[no-untyped-def]
        from app.analysis.judge import Usage
        from app.analysis.llm import LLMResult

        if schema is hp.PayoffLLM:
            self.payoff_calls += 1
            return LLMResult("ok", self.model, parsed=hp.PayoffLLM(first_frame=self.first_frame))
        self.calls += 1
        self.content = content
        if self.error:
            raise StepError(self.error)
        budget_check(0.01)
        validate(self.plan)
        result = LLMResult("ok", self.model, parsed=self.plan, usage=Usage(1000, 100))
        record(result)
        return result


def _worker(settings: Settings, sf: sessionmaker[Session], editor) -> Worker:  # type: ignore[no-untyped-def]
    settings.render_x264_preset = "ultrafast"
    settings.min_free_disk_gb = 0
    return Worker(
        settings,
        sf,
        Adapters(
            downloader=FakeDownloader(),
            media=FfmpegTool(),
            transcriber=FakeTranscriber(),
            editor=editor,
        ),
    )


def _create(client: TestClient, folder: Path, files: list[str], **extra) -> list[dict]:  # type: ignore[no-untyped-def]
    body = {"folder": str(folder), "files": files, "game": "Dragon Game", "cta": "Play it!",
            "mention": "Game name: Dragon Game", **extra}  # fmt: skip
    r = client.post("/api/rushes/shorts", json=body)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    make_test_video(tmp_path / "rushes" / "Hatches" / "Candy King.mp4", 9.0)
    (tmp_path / "rushes" / "notes.txt").write_text("x")
    return tmp_path / "rushes"


@requires_ffmpeg
def test_rush_to_short_then_new_text(
    client: TestClient, migrated: Settings, session_factory: sessionmaker[Session], folder: Path
) -> None:
    segments = [
        {"start": 0.5, "end": 4.5, "speed": 1.0, "focus_x": 0.5},
        {"start": 5.0, "end": 9.0, "speed": 1.25, "focus_x": 0.4},
    ]
    editor = _HookEditor(_llm_plan(segments=segments, payoff_t=7.0))
    worker = _worker(migrated, session_factory, editor)

    listed = client.post("/api/rushes/scan", json={"folder": str(folder)}).json()["files"]
    assert [(f["path"], f["group"], f["project_id"]) for f in listed] == [
        ("Hatches/Candy King.mp4", "Hatches", None)
    ]
    created = _create(client, folder, [listed[0]["path"]])[0]
    worker.run_once()
    r = client.get(f"/api/renders/{created['render_id']}").json()
    assert r["job_status"] == "completed", r["job_error"]
    assert r["ready"] and r["plan_engine"] == "llm" and r["profile_name"] == "Accroche simple"
    assert r["duration_seconds"] == pytest.approx(7.2, abs=0.05)
    assert abs(r["qc"]["measures"]["duration"] - 7.2) < 0.1
    assert abs(r["qc"]["measures"]["integrated_lufs"] + 14) < 1.5
    assert r["publication"]["music_suggestion"]["note"]
    assert sum(c["type"] == "image" for c in editor.content) == len(hp.frame_times(9.0))
    # L'original n'est ni déplacé ni modifié, et le dossier signale le rush déjà importé.
    assert (folder / listed[0]["path"]).is_file()
    again = client.post("/api/rushes/scan", json={"folder": str(folder)}).json()["files"]
    assert again[0]["project_id"] == created["project_id"]

    new = client.post(f"/api/renders/{r['id']}/hook", json={"hook_text": " My own line 💀 "})
    assert new.status_code == 201, new.text
    worker.run_once()
    second = client.get(f"/api/renders/{new.json()['id']}").json()
    assert second["ready"] and second["plan"]["hook_text"] == "My own line 💀"
    assert second["plan"]["segments"] == r["plan"]["segments"]
    assert editor.calls == 1 and second["cost_usd"] == 0
    # Chute recalée par le second regard : 7,0 - 1,5 + 5 × 0,12 s.
    assert editor.payoff_calls == 1 and r["plan"]["payoff_t"] == 6.1

    exported = client.post(f"/api/renders/{r['id']}/confirm-export", json={"acknowledged": True})
    assert exported.status_code == 200 and Path(exported.json()["exported_path"]).is_file()


@requires_ffmpeg
def test_silent_vertical_short_rush_with_ai_down(
    client: TestClient, migrated: Settings, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    wide = make_test_video(tmp_path / "wide.mp4", 3.0, audio=False)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(wide), "-vf", "crop=134:240",
         str(tmp_path / "Tiny clip 2.mp4")],
        check=True,
    )  # fmt: skip
    worker = _worker(migrated, session_factory, _HookEditor(error="Clé API refusée."))
    created = _create(client, tmp_path, ["Tiny clip 2.mp4"])[0]
    worker.run_once()
    r = client.get(f"/api/renders/{created['render_id']}").json()
    assert r["job_status"] == "completed", r["job_error"]
    assert r["ready"] and r["plan_engine"] == "fallback" and r["plan"]["hook_text"] == "Tiny clip"
    warnings = " ".join(r["plan"]["warnings"])
    assert "Clé API refusée" in warnings and "sans son" in warnings
    duration = next(c for c in r["qc"]["checks"] if c["key"] == "duration")
    assert not duration["ok"] and duration["level"] == "warning"  # 3 s : signalé, pas bloqué


@requires_ffmpeg
def test_previous_hooks_are_given_to_avoid_repeating_them(
    client: TestClient, migrated: Settings, session_factory: sessionmaker[Session], folder: Path
) -> None:
    editor = _HookEditor(_llm_plan())
    worker = _worker(migrated, session_factory, editor)
    for _ in range(2):
        _create(client, folder, ["Hatches/Candy King.mp4"])
        first = json.dumps(editor.content, ensure_ascii=False)
        worker.run_once()
    assert "already used" not in first  # contenu du premier appel
    assert "- Name a rarer pull 😭" in json.dumps(editor.content, ensure_ascii=False)


def test_folder_and_files_are_validated(client: TestClient, tmp_path: Path) -> None:
    assert client.post("/api/rushes/scan", json={"folder": "relatif"}).status_code == 400
    missing = client.post("/api/rushes/scan", json={"folder": str(tmp_path / "absent")})
    assert missing.status_code == 404
    (tmp_path / "in").mkdir()
    (tmp_path / "secret.mp4").write_bytes(b"x")
    (tmp_path / "in" / "a.txt").write_text("x")
    results = _create(client, tmp_path / "in", ["../secret.mp4", "a.txt", "absent.mp4"])
    assert [r["status"] for r in results] == ["rejected"] * 3
    bad = client.post("/api/rushes/shorts", json={"folder": str(tmp_path), "files": ["a.mp4"],
                      "hashtags": ["#a b; rm"]})  # fmt: skip
    assert bad.status_code == 422


def test_same_rush_is_queued_once_and_kept_by_cleanup(
    client: TestClient, migrated: Settings, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    from datetime import timedelta

    from app.core.time import utcnow
    from app.models import SourceMedia
    from app.services.storage import _source_items

    (tmp_path / "a.mp4").write_bytes(b"fake" * 10)
    first = _create(client, tmp_path, ["a.mp4"])[0]
    second = _create(client, tmp_path, ["a.mp4"])[0]
    assert (first["status"], second["status"]) == ("created", "rejected")
    migrated.retention_source_days = 1
    job_id = client.get(f"/api/renders/{first['render_id']}").json()["job_id"]
    assert client.post(f"/api/jobs/{job_id}/cancel").status_code == 200
    with session_factory() as s:
        source = s.query(SourceMedia).one()
        assert json.loads(source.metadata_json or "{}")["original_path"].endswith("a.mp4")
        media = migrated.subdir("sources") / "x.mp4"
        media.parent.mkdir(parents=True, exist_ok=True)
        media.write_bytes(b"x")
        source.media_path = migrated.to_relative(media)
        s.commit()
        assert _source_items(s, migrated, utcnow() + timedelta(days=30)) == []


def test_remake_is_refused_for_other_styles(client: TestClient) -> None:
    r = client.post("/api/renders/inconnu/hook", json={"hook_text": "x"})
    assert r.status_code == 404


# --------------------------------------------------------------------------- musique


def _phonk(path: Path, drop: float = 12.0, seconds: float = 24.0) -> Path:
    """Morceau d'essai : nappe aiguë, puis basses battues à partir du drop."""
    import numpy as np

    from app.audio.mix import write_wav

    sr = 48_000
    t = np.arange(int(sr * seconds)) / sr
    audio = 0.12 * np.sin(2 * np.pi * 900 * t)
    beat = np.exp(-((t - drop) % 0.5) * 9) * (t >= drop)
    audio = audio + 0.7 * beat * np.sin(2 * np.pi * 55 * t)
    write_wav(path, np.stack([audio, audio]).astype(np.float32), sr)
    return path


def test_drop_lands_on_the_payoff(tmp_path: Path) -> None:
    from app.audio.mix import read_audio
    from app.audio.music_sync import best_offset

    mono = read_audio(_phonk(tmp_path / "m.wav"), sr=48_000).mean(axis=0)
    start, rise = best_offset(mono, 48_000, 9.0, 6.0)
    assert start + 6.0 == pytest.approx(12.0, abs=0.08)
    assert rise > 0.2
    assert best_offset(mono[:48_000], 48_000, 9.0, 6.0) == (0.0, 0.0)  # morceau trop court


def test_output_time_follows_cuts_and_speed() -> None:
    segments = [hp.Segment(start=2, end=4), hp.Segment(start=10, end=14, speed=2)]
    assert hp.output_time(segments, 3) == 1
    assert hp.output_time(segments, 12) == 3
    assert hp.output_time(segments, 99) == 4


@requires_ffmpeg
def test_music_needs_a_confirmed_license_then_is_mixed(
    client: TestClient, migrated: Settings, session_factory: sessionmaker[Session], folder: Path
) -> None:
    _phonk(migrated.subdir("music") / "Fonk.wav")
    assert client.post("/api/music/scan").json()["added"] == 1
    track = client.get("/api/music").json()[0]
    refused = client.post(
        "/api/rushes/shorts",
        json={"folder": str(folder), "files": ["Hatches/Candy King.mp4"], "music": track["id"]},
    )
    assert refused.status_code == 400 and "licence" in refused.json()["error"]["message"]

    worker = _worker(migrated, session_factory, _HookEditor(_llm_plan()))
    first = _create(client, folder, ["Hatches/Candy King.mp4"])[0]  # « auto », rien d'autorisé
    worker.run_once()
    r = client.get(f"/api/renders/{first['render_id']}").json()
    assert r["ready"] and any("aucun morceau autorisé" in w for w in r["plan"]["warnings"])
    assert r["credits"] == [] and r["publication"]["music_suggestion"]

    body = {"title": "Fonk", "artist": "DJ Test", "license": "Pixabay", "license_confirmed": True}
    assert client.patch(f"/api/music/{track['id']}", json=body).status_code == 200
    again = client.post(
        f"/api/renders/{r['id']}/hook",
        json={"hook_text": r["plan"]["hook_text"], "music": track["id"]},
    )
    assert again.status_code == 201, again.text
    worker.run_once()
    m = client.get(f"/api/renders/{again.json()['id']}").json()
    assert m["ready"], m["job_error"]
    assert m["audio_report"]["music"]["status"] == "added"
    assert m["audio_report"]["music"]["title"] == "Fonk"
    assert m["plan"]["warnings"] == [] and m["cost_usd"] == 0
    assert 'Music: "Fonk" — DJ Test (Pixabay)' in m["publication"]["tiktok"]["caption"]
    assert abs(m["qc"]["measures"]["integrated_lufs"] + 14) < 1.5
    assert m["qc"]["measures"]["true_peak_dbfs"] < -0.5

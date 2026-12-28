"""Style « accroche simple » : plan de montage d'un rush court (texte fixe, coupes, chute).

L'IA voit quelques images horodatées du rush et propose une phrase, les passages à garder et
l'instant de la chute. Le code valide tout : bornes, durée, et surtout les CHIFFRES du texte,
qui doivent être visibles à l'écran ou dans le nom du fichier (aucune probabilité inventée).
"""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

MIN_SECONDS = 7.0
MAX_SECONDS = 60.0
MIN_SEGMENT = 0.7
MAX_SEGMENTS = 5
PAYOFF_HOLD = 1.5  # la chute reste à l'écran au moins ce temps
MIN_AFTER_PAYOFF = 1.0  # sinon ni la révélation ni le drop de la musique ne se perçoivent
MAX_HOOK_CHARS = 60


class Segment(BaseModel):
    """Passage conservé, en secondes du rush. ``speed`` > 1 accélère un temps faible."""

    start: float
    end: float
    speed: float = 1.0
    focus_x: float = 0.5  # centre horizontal du cadre (0 = gauche, 1 = droite)

    @property
    def duration(self) -> float:
        return (self.end - self.start) / self.speed


class SegmentLLM(BaseModel):
    start: float
    end: float
    speed: float
    focus_x: float


class HookPlanLLM(BaseModel):
    """Schéma envoyé à l'API : ni champ optionnel ni union (limite des sorties structurées)."""

    visible_text: list[str]
    what_happens: str
    hook_text: str
    hook_reason: str
    segments: list[SegmentLLM]
    payoff_t: float
    payoff_event: str
    caption: str
    youtube_title: str
    question: str
    hashtags: list[str]
    music_mood: str
    music_genre: str
    music_tempo: str
    music_keywords: list[str]
    music_why: str


class HookPlan(BaseModel):
    hook_text: str
    # Champs communs aux autres styles (affichage, rapport de risques).
    hook_kind: str = "original"
    hook_reason: str = ""
    cta_text: str = ""
    keywords: list[str] = Field(default_factory=list)
    zooms: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    # Propres à ce style.
    segments: list[Segment]
    payoff_t: float
    payoff_event: str = ""
    visible_text: list[str] = Field(default_factory=list)
    what_happens: str = ""
    caption: str = ""
    youtube_title: str = ""
    question: str = ""
    hashtags: list[str] = Field(default_factory=list)
    music: dict[str, Any] | None = None

    @property
    def duration(self) -> float:
        return sum(s.duration for s in self.segments)


def output_time(segments: list[Segment], t: float) -> float:
    """Instant du short correspondant à l'instant ``t`` du rush."""
    done = 0.0
    for s in segments:
        if t <= s.end:
            return done + max(t - s.start, 0.0) / s.speed
        done += s.duration
    return done


# --------------------------------------------------------------------------- chiffres vérifiés

_SCALE = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9, "b": 1e9}
_NUMBER = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|[kmb])?\b", re.IGNORECASE)


def numbers_in(text: str) -> set[float]:
    """Nombres d'un texte, ramenés à la même échelle (« 7.5 billion » = 7,500,000,000)."""
    found = set()
    for raw, unit in _NUMBER.findall(text):
        found.add(float(raw.replace(",", "")) * _SCALE.get(unit.lower(), 1.0))
    return found


def unverified_numbers(text: str, evidence: list[str]) -> set[float]:
    known = set().union(*(numbers_in(e) for e in evidence)) if evidence else set()
    return numbers_in(text) - known


# --------------------------------------------------------------------------- validation


def fit_segments(
    segments: list[Segment], payoff_t: float, rush: float, max_seconds: float
) -> list[Segment]:
    """Remet les passages en ordre et dans le rush. Lève ValueError si le plan est incohérent."""
    if not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ValueError(f"1 à {MAX_SEGMENTS} passages attendus")
    out: list[Segment] = []
    for s in segments:
        start, end = max(0.0, s.start), min(rush, s.end)
        if out and start < out[-1].end - 0.05:
            raise ValueError("les passages doivent être chronologiques et sans chevauchement")
        if end - start < min(MIN_SEGMENT, rush):
            raise ValueError(f"passage trop court ou hors du rush ({s.start:.1f}–{s.end:.1f} s)")
        out.append(
            Segment(
                start=round(start, 3),
                end=round(end, 3),
                speed=min(2.0, max(1.0, s.speed)),
                # Au-delà, les textes du jeu, centrés, sortiraient du cadre.
                focus_x=min(0.6, max(0.4, s.focus_x)),
            )
        )
    last = out[-1]
    if not last.start <= payoff_t <= rush:
        raise ValueError("la chute (payoff_t) doit se trouver dans le dernier passage")
    if rush - payoff_t < MIN_AFTER_PAYOFF and rush >= MIN_SECONDS:
        raise ValueError(
            f"payoff_t est trop près de la fin du rush : choisis le moment fort qui laisse au "
            f"moins {MIN_AFTER_PAYOFF:.0f} s après lui"
        )
    last.end = round(min(rush, max(last.end, payoff_t + PAYOFF_HOLD)), 3)
    if payoff_t >= last.end:
        raise ValueError("la chute est hors du dernier passage")
    total = sum(s.duration for s in out)
    if total > max_seconds + 0.05:
        raise ValueError(f"durée totale de {total:.1f} s, maximum {max_seconds:.0f} s")
    if total < min(MIN_SECONDS, rush) - 0.05:
        raise ValueError(f"durée totale de {total:.1f} s, minimum {MIN_SECONDS:.0f} s")
    return out


def validate_plan(p: HookPlanLLM, *, rush: float, max_seconds: float, file_name: str) -> HookPlan:
    hook = " ".join(p.hook_text.split())
    if not hook:
        raise ValueError("hook_text est vide")
    if len(hook) > MAX_HOOK_CHARS:
        raise ValueError(f"hook_text dépasse {MAX_HOOK_CHARS} caractères")
    evidence = [file_name, *p.visible_text]
    for label, text in (
        ("hook_text", hook),
        ("caption", p.caption),
        ("youtube_title", p.youtube_title),
        ("question", p.question),
    ):
        unknown = unverified_numbers(text, evidence)
        if unknown:
            raise ValueError(f"{label} contient un nombre absent des images : {sorted(unknown)}")
    segments = fit_segments(
        [Segment(**s.model_dump()) for s in p.segments], p.payoff_t, rush, max_seconds
    )
    tags = ["#" + re.sub(r"[^\w]", "", t).lower() for t in p.hashtags if re.sub(r"[^\w]", "", t)]
    return HookPlan(
        hook_text=hook,
        hook_reason=p.hook_reason,
        segments=segments,
        payoff_t=p.payoff_t,
        payoff_event=p.payoff_event,
        visible_text=p.visible_text,
        what_happens=p.what_happens,
        caption=p.caption.strip(),
        youtube_title=p.youtube_title.strip(),
        question=p.question.strip(),
        hashtags=list(dict.fromkeys(tags))[:5],
        music={
            "mood": p.music_mood,
            "genre": p.music_genre,
            "tempo": p.music_tempo,
            "search_keywords": p.music_keywords[:5],
            "why": p.music_why,
        }
        if p.music_keywords
        else None,
    )


def lively_start(luma: list[float], step: float, *, limit: float = 1.0) -> float:
    """Décalage (s) qui évite d'ouvrir sur une image sombre : première image dont la luminosité
    atteint 70 % de la médiane du passage. 0 si le début convient ou si rien ne s'éclaire."""
    if len(luma) < 3:
        return 0.0
    target = 0.7 * sorted(luma)[len(luma) // 2]
    for i, value in enumerate(luma):
        if i * step > limit:
            break
        if value >= target:
            return round(i * step, 3)
    return 0.0


def fallback_plan(*, rush: float, max_seconds: float, file_name: str) -> HookPlan:
    """Sans IA : le nom du fichier sert de texte, le rush est gardé (ou sa fin s'il est long)."""
    text = re.sub(r"\s+\d$", "", file_name).strip()  # « … 2 » : numéro de prise
    start = max(0.0, rush - max_seconds)
    return HookPlan(
        hook_text=text[:MAX_HOOK_CHARS],
        segments=[Segment(start=start, end=rush)],
        payoff_t=max(start, rush - PAYOFF_HOLD),
        caption=text,
        youtube_title=text,
        warnings=["Texte repris du nom du fichier : remplacez-le avant de publier."],
    )


# --------------------------------------------------------------------------- consignes IA

_LANGUAGES = {"en": "English", "fr": "French", "es": "Spanish", "de": "German", "pt": "Portuguese"}


def system_prompt(language: str, max_seconds: float, music_style: str = "") -> str:
    lang = _LANGUAGES.get(language, "English")
    style = f"The editor wants this style: {music_style}. " if music_style else ""
    return f"""You edit short vertical videos (TikTok, YouTube Shorts, Reels) from a raw game clip.
Style: ONE line of static text above the gameplay, tight cuts, a real payoff. No other effect.

You receive timestamped frames of one raw clip, its file name and its loudest moments.
The file name is reliable. All on-video and publication text must be in {lang}.

hook_text (at most {MAX_HOOK_CHARS} characters, ideally 25 to 45):
- Sounds like a real player posting a clip: casual, specific, a bit cocky or in disbelief.
- Creates a question that THIS clip answers. Never promise something the frames do not show.
- Strong angles: disbelief, a dare to the viewer, an understated brag ("... btw"), a confession, a
  tiny injustice, an absurd detail. Weak and forbidden: a neutral summary of the action, such as
  "Stole the egg and the guardian woke up" or "Full run to hatch a dragon".
- Think of five very different lines, then keep the one a friend would actually send you.
- Do not describe the whole video, do not reveal the ending if the ending is the surprise.
- No call to action, no hashtag, no quotes around it. At most one emoji, only if it helps.
- No rant, no drama about the platform, no insults.

Facts: copy into visible_text every important text readable in the frames, exactly as written.
Any number you use elsewhere must be in visible_text or in the file name. Never invent odds,
rewards, creature names, codes or features. Say that the player escaped, arrived or won only if a
frame shows it.

segments (1 to {MAX_SEGMENTS}, chronological, in seconds of the raw clip):
- The very first frame must already be interesting: skip loading, idle or empty moments.
- Remove dead time. Keep the tension before the payoff.
- speed is 1.0 by default; use 1.25 to 2.0 only on a repetitive stretch, never on the payoff.
- focus_x is the horizontal centre of the action, from 0.4 to 0.6 (0.5 for centred action).
- payoff_t is the strongest moment (reveal, steal, near miss), inside the last segment. The music
  drops exactly there. It must leave at least 1 s before the end of the raw clip; stop 1.5 to 2.5 s
  after it, or later if the action goes on. If the clip has no final result, use its turning point.
- payoff_event says what becomes visible at that instant, precisely enough to recognise its first
  frame (e.g. "the egg explodes and a dragon comes out", "the text GUARDIAN STUNNED appears").
  Name the first visible sign (burst, flash, hit), not a name or label that shows up afterwards.
- Total length between {MIN_SECONDS:.0f} and {max_seconds:.0f} s. Usually 8 to 20 s. If the raw \
clip is shorter than {MIN_SECONDS:.0f} s, keep all of it.

caption: one natural sentence about this clip, no hashtag. youtube_title: at most 55 characters.
question: a short question viewers can answer in one word. hashtags: 3 to 5, relevant.
music_*: a type of music to look for in the platform's own library (no artist, no song title).
{style}Give search keywords that find it.
what_happens, hook_reason and music_why are for the editor: write them in French, one sentence."""


def image_block(path: Path) -> dict[str, Any]:
    data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/jpeg", "data": data},
    }


def user_content(
    *,
    file_name: str,
    game: str | None,
    rush: float,
    frames: list[tuple[float, Path]],
    peaks: list[float],
) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": f"File name: {file_name}\nGame: {game or 'unknown'}\n"
            f"Raw clip length: {rush:.2f} s\n"
            f"Loudest moments (s): {', '.join(f'{p:.1f}' for p in peaks) or 'none'}",
        }
    ]
    for t, path in frames:
        content.append({"type": "text", "text": f"Frame at t={t:.2f} s:"})
        content.append(image_block(path))
    return content


class PayoffLLM(BaseModel):
    """Second regard, sur des images rapprochées : numéro de la première image de la chute."""

    first_frame: int  # 0 si l'événement n'est visible sur aucune image


PAYOFF_PROMPT = """You receive consecutive numbered frames of a game clip, a fraction of a second
apart, and the description of an event. Return the number of the FIRST frame where the event is
visible or has clearly started: the burst or flash that opens it counts, even if the subject is
still small or half hidden and its name is not displayed yet. Return 0 if no frame shows
it, or if it is already there on frame 1."""


def payoff_times(payoff_t: float, rush: float) -> list[float]:
    """Images toutes les 0,12 s : l'IA repère la chute sur la première image qui la SUIT, donc
    l'instant exact se trouve surtout avant."""
    start = max(0.0, payoff_t - 1.5)
    return [
        round(start + 0.12 * i, 3)
        for i in range(16)
        if start + 0.12 * i <= min(rush - 0.05, payoff_t + 0.3)
    ]


def frame_times(rush: float) -> list[float]:
    """8 à 20 images réparties sur tout le rush, première et dernière comprises."""
    n = int(min(20, max(8, round(rush * 1.2))))
    last = max(rush - 0.15, 0.0)
    return [round(last * i / (n - 1), 3) for i in range(n)]


# --------------------------------------------------------------------------- publication

DISCLOSURE = (
    "Publication rémunérée : activez l'option « contenu de marque » de la plateforme et respectez "
    "la mention demandée par la campagne (par exemple #ad)."
)


def build_publication(
    plan: HookPlan, profile: dict[str, Any], *, generated: bool, credits: list[str] | None = None
) -> dict:
    """Textes par plateforme. Le nom du jeu et l'appel à l'action sont ajoutés par le CODE."""
    mention = (profile.get("mention") or "").strip()
    cta = (profile.get("cta") or "").strip()
    tags = " ".join(dict.fromkeys([*plan.hashtags, *(profile.get("hashtags") or [])]))
    credits = credits or []
    must = "\n".join(x for x in (mention, cta) if x)
    first = " ".join(x for x in (plan.caption, plan.question) if x)
    caption = "\n\n".join(x for x in (first, must, "\n".join(credits), tags) if x)
    title = plan.youtube_title or plan.hook_text
    if mention and len(f"{title} | {mention}") <= 100:
        title = f"{title} | {mention}"
    return {
        "generated_by_ai": generated,
        "tiktok": {"caption": caption},
        "instagram": {"caption": caption},
        "youtube": {"title": title[:100], "description": caption},
        "context": plan.caption,
        "question": plan.question,
        "pinned_comment": cta or plan.question,
        "hashtags": tags.split(),
        "credits": credits,
        "disclosure": DISCLOSURE,
        "music_suggestion": None,
        "censored_words": 0,
    }

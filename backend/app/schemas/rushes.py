from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import RightsStatus
from app.render.hook_plan import MAX_HOOK_CHARS, MAX_SECONDS, MIN_SECONDS

Hashtag = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^#\w{1,50}$")]


class RushScan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str = Field(min_length=1, max_length=1000)


class RushFile(BaseModel):
    path: str  # relatif au dossier analysé
    name: str
    group: str
    size_bytes: int
    project_id: str | None = None  # déjà importé


class RushFolder(BaseModel):
    folder: str
    files: list[RushFile]
    truncated: bool = False


class HookOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game: str | None = Field(default=None, max_length=120)
    language: str = Field(default="en", pattern="^(en|fr|es|de|pt)$")
    cta: str = Field(default="", max_length=150)
    mention: str = Field(default="", max_length=150)
    hashtags: list[Hashtag] = Field(default_factory=list, max_length=8)
    max_seconds: float = Field(default=MAX_SECONDS, ge=MIN_SECONDS, le=MAX_SECONDS)
    progress_bar: bool = True
    # « auto » : un morceau autorisé de la bibliothèque ; « none » : aucun ; sinon son identifiant.
    music: str = Field(default="auto", max_length=32)
    music_style: str = Field(default="phonk / funk, Spanish vocals", max_length=100)
    game_under_db: float = Field(default=9.0, ge=0, le=40)  # son du jeu sous la musique


class RushCreate(HookOptions):
    # Campagne validée : ses règles remplacent jeu, mention, appel à l'action, hashtags et langue.
    campaign_id: str | None = Field(default=None, max_length=32)
    folder: str = Field(min_length=1, max_length=1000)
    files: list[str] = Field(min_length=1, max_length=20)
    rights_status: RightsStatus = RightsStatus.UNKNOWN
    rights_note: str | None = Field(default=None, max_length=2000)


class RushResult(BaseModel):
    path: str
    status: str  # created | rejected
    message: str | None = None
    project_id: str | None = None
    render_id: str | None = None


class HookRemake(BaseModel):
    """Nouveau montage d'un short avec un autre texte ou une autre musique (sans appel à l'IA)."""

    model_config = ConfigDict(extra="forbid")

    hook_text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_HOOK_CHARS)
    ]
    music: str | None = Field(default=None, max_length=32)  # None : inchangée

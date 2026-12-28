from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.campaigns.brief import Brief


class LinkOut(BaseModel):
    id: str
    label: str
    url: str
    page: int
    private: bool = False


class CampaignOut(BaseModel):
    id: str
    name: str
    status: str
    error_message: str | None
    file_name: str | None
    brief: Brief
    links: list[LinkOut]
    has_logo: bool
    has_end_card: bool
    missing: list[str]  # ce qui manque pour respecter le brief (informatif)
    cost_usd: float
    created_at: datetime
    updated_at: datetime


class CampaignUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    brief: Brief
    private_links: list[str] = Field(default_factory=list, max_length=200)
    validated: bool = False


class CampaignCreate(BaseModel):
    """Fiche créée à la main, sans PDF ni IA."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)

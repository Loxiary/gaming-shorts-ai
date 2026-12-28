"""Campagne d'une marque : fiche tirée d'un brief PDF, puis corrigée et validée (Phase 15)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.models.base import Base, UTCDateTime, new_id


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # extracting | draft | validated | failed — seule une fiche validée sert à créer des shorts.
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    error_message: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(String(300))
    # Empreinte du PDF : le même brief n'est jamais analysé (ni payé) deux fois.
    file_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    brief_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    links_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    logo_path: Mapped[str | None] = mapped_column(String(500))
    end_card_path: Mapped[str | None] = mapped_column(String(500))
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('extracting', 'draft', 'validated', 'failed')", name="campaign_status_valid"
        ),
    )

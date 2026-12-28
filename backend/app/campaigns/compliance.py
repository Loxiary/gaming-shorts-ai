"""Liste de contrôle d'un short face au brief. Elle informe : elle ne bloque jamais l'export.

- ok : vérifié par le code ; fixed : ajouté ou corrigé par l'outil ; failed : non respecté ;
- todo : à faire par l'utilisateur ; review : à juger en regardant la vidéo ;
- unverifiable : dépend des résultats ; refused : demande que l'outil n'exécute pas.
"""

from __future__ import annotations

import re
from typing import Any

from app.campaigns.brief import Brief

PLATFORMS = ("tiktok", "instagram", "youtube")
_ORDER = ["failed", "todo", "review", "refused", "unverifiable", "fixed", "ok"]
_MANUAL = {
    "user_action": ("todo", "À faire par vous au moment de publier, ou après."),
    "account": ("todo", "Vérifiez le compte avec lequel vous publiez."),
    "performance": ("unverifiable", "Dépend des résultats de la publication."),
    "content": ("review", "À vérifier en regardant la vidéo et en relisant les textes."),
    "fake_engagement": (
        "refused",
        "Engagement simulé : risqué pour votre compte. L'outil ne le fait pas ; répondez plutôt "
        "aux vraies questions.",
    ),
}


def texts_of(pub: dict[str, Any]) -> dict[str, str]:
    return {
        "tiktok": pub["tiktok"]["caption"],
        "instagram": pub["instagram"]["caption"],
        "youtube": pub["youtube"]["description"],
    }


def evaluate(
    brief: Brief,
    pub: dict[str, Any],
    *,
    language: str,
    logo: bool,
    end_card_seconds: float,
    qr: bool | None,
    private_urls: list[str] | None = None,
) -> list[dict[str, Any]]:
    """``qr`` : QR code relu dans la vidéo produite (None si l'écran de fin n'en contient pas)."""
    texts = texts_of(pub)
    auto = {
        "mention": _mention(brief, texts),
        "cta": _cta(brief, texts, pub.get("pinned_comment") or ""),
        "hashtag": _hashtags(brief, texts),
        "link": _link(brief, texts),
        "language": ("ok", f"Vidéo demandée en « {language} ».")
        if language == brief.language
        else ("failed", f"Vidéo en « {language} » au lieu de « {brief.language} »."),
        "logo": ("fixed", "Logo incrusté du début à la fin.")
        if logo
        else ("failed", "Logo absent : ajoutez-le dans la fiche de la campagne."),
        "end_card": _end_card(brief, end_card_seconds, qr),
        "private_link": _private(pub, private_urls or []),
    }
    items = []
    for rule in brief.rules:
        status, detail = auto.get(rule.check) or _MANUAL[rule.check]
        if rule.check == "fake_engagement" and rule.kind == "rejection":
            status, detail = "ok", "L'outil n'achète ni ne simule aucun engagement."
        if rule.check == "link" and re.search(r"\bbio\b", rule.text, re.IGNORECASE):
            status, detail = "todo", "Le lien en bio est à ajouter vous-même sur votre compte."
        items.append(
            {
                "text": rule.text,
                "kind": rule.kind,
                "quote": rule.quote,
                "page": rule.page,
                "status": status,
                "detail": detail,
            }
        )
    return sorted(items, key=lambda i: _ORDER.index(i["status"]))


def _private(pub: dict[str, Any], urls: list[str]) -> tuple[str, str]:
    text = " ".join([*texts_of(pub).values(), pub["youtube"]["title"], pub["pinned_comment"]])
    if any(u.split("://", 1)[-1] in text for u in urls):
        return "failed", "Un lien réservé apparaît dans un texte : retirez-le."
    if not urls:
        return "review", "Aucun lien marqué comme privé dans la fiche : vérifiez-la."
    return "ok", "Aucun lien réservé dans les textes à publier."


def _everywhere(needle: str, texts: dict[str, str]) -> bool:
    return all(needle.lower() in t.lower() for t in texts.values())


def _mention(brief: Brief, texts: dict[str, str]) -> tuple[str, str]:
    first = {p: getattr(brief, f"{p}_first_line") for p in PLATFORMS}
    wrong = [p for p in PLATFORMS if first[p] and not texts[p].startswith(first[p])]
    if wrong:
        return "failed", f"Première ligne incorrecte : {', '.join(wrong)}."
    expected = [x for x in (brief.mention, brief.product_name) if x]
    missing = [x for x in expected if not _everywhere(x, texts)]
    if missing:
        return "failed", f"Absent d'une légende : « {missing[0]} »."
    if not expected and not any(first.values()):
        return "review", "Aucune formulation exacte dans la fiche : relisez les textes."
    return "fixed", "Présent dans les textes des trois plateformes."


def _cta(brief: Brief, texts: dict[str, str], pinned: str) -> tuple[str, str]:
    if not brief.cta:
        return "failed", "Aucun appel à l'action dans la fiche de la campagne."
    if _everywhere(brief.cta, texts) and brief.cta in pinned:
        return "fixed", "Dans les trois légendes et le commentaire à épingler (à publier)."
    return "failed", "Appel à l'action absent d'un des textes."


def _hashtags(brief: Brief, texts: dict[str, str]) -> tuple[str, str]:
    wanted = [*brief.hashtags, *([brief.last_hashtag] if brief.last_hashtag else [])]
    if not wanted:
        return "review", "Aucun hashtag dans la fiche : relisez les textes."
    missing = [t for t in wanted if not _everywhere(t, texts)]
    if missing:
        return "failed", f"Hashtag absent : {', '.join(missing)}."
    if brief.last_hashtag and not all(t.endswith(brief.last_hashtag) for t in texts.values()):
        return "failed", f"{brief.last_hashtag} n'est pas le dernier hashtag."
    return "fixed", "Hashtags présents, dans le bon ordre."


def _link(brief: Brief, texts: dict[str, str]) -> tuple[str, str]:
    if not brief.youtube_link:
        return "todo", "Aucun lien dans la fiche : ajoutez-le vous-même si le brief l'exige."
    if brief.youtube_link in texts["youtube"]:
        return "fixed", "Lien complet dans la description YouTube."
    return "failed", "Lien absent de la description YouTube."


def _end_card(brief: Brief, seconds: float, qr: bool | None) -> tuple[str, str]:
    if seconds <= 0:
        return "failed", "Écran de fin absent : ajoutez l'image dans la fiche de la campagne."
    if seconds + 0.01 < brief.end_card_seconds:
        return "failed", f"Écran de fin de {seconds:g} s, trop court."
    if qr is False:
        return "failed", "Le QR code n'est pas lisible dans la vidéo produite."
    read = " QR code relu avec succès dans la vidéo." if qr else ""
    return "fixed", f"Écran de fin affiché {seconds:g} s.{read}"

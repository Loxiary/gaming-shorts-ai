"""Campagnes : lecture d'un brief PDF, fiche validée, application aux shorts, conformité."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.campaigns import brief as cb
from app.campaigns.compliance import evaluate
from app.core.config import Settings
from app.render import hook_plan as hp
from tests.fakes import make_test_video, requires_ffmpeg
from tests.test_hook_style import _HookEditor, _llm_plan, _worker

SECRET = "https://example.com/private-clippers"
PUBLIC = "https://try.example.com/?utm=abc"
LINES = [
    "Dragon Demo campaign guide for clippers",
    "Put Game name: Dragon Demo in the post caption",
    "Keep this link private and never publish it",
    "Show the logo during the whole clip and the QR card for 3 seconds",
    "Use another account to ask a question",
    "Reach one percent engagement",
]


def make_pdf(lines: list[str] = LINES, links: tuple[str, ...] = (SECRET, PUBLIC)) -> bytes:
    """Petit PDF fictif écrit à la main : une page de texte, un lien par ligne de tête."""
    text = "\n".join(f"BT /F1 12 Tf 50 {740 - 30 * i} Td ({s}) Tj ET" for i, s in enumerate(lines))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources "
        "<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Annots ["
        + " ".join(
            f"<< /Type /Annot /Subtype /Link /Rect [48 {736 - 30 * i} 400 {752 - 30 * i}] "
            f"/A << /S /URI /URI ({u}) >> >>"
            for i, u in enumerate(links)
        )
        + "] >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )


def _rule(check: str, quote: str = "", kind: str = "required") -> dict:
    return {"text": f"Règle {check}", "kind": kind, "quote": quote, "page": 1, "check": check}


def _parsed(**changes) -> cb.BriefLLM:  # type: ignore[no-untyped-def]
    base = {
        "campaign_name": "Dragon Demo",
        "product_name": "Dragon Demo",
        "goal": "Faire jouer.",
        "audience": "",
        "video_needed": True,
        "language": "en",
        "cta": "Play Dragon Demo now!",
        "mention": "Game name: Dragon Demo",
        "tiktok_first_line": "@demo_tt",
        "instagram_first_line": "@demo.ig",
        "youtube_first_line": "@Demo-yt",
        "hashtags": ["roblox"],
        "last_hashtag": "#ad",
        "youtube_link": "L2",
        "private_links": ["L1", "L99"],
        "logo_required": True,
        "end_card_seconds": 3,
        "max_seconds": 0,
        "payout": "",
        "deadline": "",
        "hook_ideas": ["btw"],
        "facts": ["Steal eggs"],
        "forbidden": ["Fake odds"],
        "rules": [
            _rule("mention", "Put “Game name: Dragon Demo” in the post caption"),
            _rule("logo", "phrase absente du brief"),
            _rule("end_card"),
            _rule("hashtag"),
            _rule("link"),
            _rule("cta"),
            _rule("language"),
            _rule("fake_engagement"),
            _rule("performance"),
            _rule("private_link"),
            _rule("inconnu"),
        ],
    }
    return cb.BriefLLM.model_validate({**base, **changes})


class _BriefLLM:
    configured, model = True, "fake"

    def __init__(self, parsed: cb.BriefLLM | None = None, error: str | None = None) -> None:
        self.parsed, self.error, self.calls, self.sent = parsed or _parsed(), error, 0, ""

    def call(self, *, content, budget_check, record, validate, **_):  # type: ignore[no-untyped-def]
        from app.analysis.judge import Usage
        from app.analysis.llm import LLMResult

        self.calls += 1
        self.sent = json.dumps(content, ensure_ascii=False)
        budget_check(0.05)
        if not self.error:
            validate(self.parsed)
        ok = self.error is None
        result = LLMResult(
            "ok" if ok else "failed",
            self.model,
            parsed=self.parsed if ok else None,
            usage=Usage(1000, 1000),
            error=self.error,
        )
        record(result)
        return result


def _upload(client: TestClient, data: bytes, name: str = "Guide.pdf"):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/campaigns/pdf",
        params={"file_name": name},
        content=data,
        headers={"Content-Type": "application/pdf"},
    )


def _save(client: TestClient, c: dict, **changes) -> dict:  # type: ignore[no-untyped-def]
    body = {
        "name": c["name"],
        "brief": c["brief"],
        "private_links": [x["id"] for x in c["links"] if x["private"]],
        "validated": True,
        **changes,
    }
    r = client.put(f"/api/campaigns/{c['id']}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- lecture


def test_pdf_is_read_locally_and_addresses_are_hidden() -> None:
    shown = [*LINES, "See https://example.com/visible or discord.gg/hidden"]
    pages, links = cb.read_pdf(make_pdf(shown))
    assert "Game name: Dragon Demo" in pages[0]
    assert [(x.id, x.url) for x in links] == [("L1", SECRET), ("L2", PUBLIC)]
    assert links[0].label == LINES[0]
    sent = cb.user_content(pages, links)[0]["text"]
    for hidden in (SECRET, PUBLIC, "visible", "discord.gg", "private-clippers", "utm"):
        assert hidden not in sent
    assert "example.com" in sent  # seul le nom du site est transmis


def test_link_label_showing_its_own_address_is_removed() -> None:
    _, links = cb.read_pdf(make_pdf([SECRET, *LINES], links=(SECRET,)))
    assert links[0].label == "(sans libellé)"


@pytest.mark.parametrize(
    ("data", "message"),
    [(b"hello", "pas un PDF"), (b"%PDF-1.4 broken", "illisible"), (make_pdf(["ab"]), "scanné")],
)
def test_unusable_pdf_is_refused_before_any_cost(
    client: TestClient, data: bytes, message: str
) -> None:
    llm = client.app.state.brief_llm = _BriefLLM()  # type: ignore[attr-defined]
    r = _upload(client, data)
    assert r.status_code == 400 and message in r.json()["error"]["message"]
    assert llm.calls == 0


def test_quotes_are_checked_and_private_link_is_never_the_public_one() -> None:
    pages, links = cb.read_pdf(make_pdf())
    brief, private = cb.to_brief(_parsed(), pages, links)
    assert [r.quote_found for r in brief.rules[:2]] == [True, False]
    assert brief.rules[-1].check == "content"  # contrôle inconnu
    assert brief.youtube_link == PUBLIC and private == {"L1"}
    leaked, _ = cb.to_brief(_parsed(youtube_link="L1"), pages, links)
    assert leaked.youtube_link == ""


# --------------------------------------------------------------------------- fiche


def test_same_brief_is_paid_once_then_validated(client: TestClient) -> None:
    llm = client.app.state.brief_llm = _BriefLLM()  # type: ignore[attr-defined]
    first = _upload(client, make_pdf())
    assert first.status_code == 202 and first.json()["status"] == "extracting"
    c = client.get(f"/api/campaigns/{first.json()['id']}").json()
    assert c["status"] == "draft" and c["name"] == "Dragon Demo" and c["cost_usd"] > 0
    assert SECRET not in llm.sent
    assert len(c["missing"]) == 2  # logo et écran de fin
    assert _upload(client, make_pdf(), "Autre nom.pdf").json()["id"] == c["id"]
    assert llm.calls == 1

    refused = client.put(
        f"/api/campaigns/{c['id']}",
        json={"name": "x", "brief": {**c["brief"], "cta": ""}, "validated": True},
    )
    assert refused.status_code == 400
    private = {"name": "x", "brief": c["brief"], "private_links": ["L2"], "validated": True}
    assert client.put(f"/api/campaigns/{c['id']}", json=private).status_code == 400
    assert _save(client, c)["status"] == "validated"
    assert client.delete(f"/api/campaigns/{c['id']}").status_code == 400
    assert client.delete(f"/api/campaigns/{c['id']}?confirm=true").status_code == 204


def test_failed_reading_is_explained_and_can_be_retried(client: TestClient) -> None:
    client.app.state.brief_llm = _BriefLLM(error="Réponse invalide")  # type: ignore[attr-defined]
    cid = _upload(client, make_pdf()).json()["id"]
    c = client.get(f"/api/campaigns/{cid}").json()
    assert c["status"] == "failed" and "Réponse invalide" in c["error_message"]
    client.app.state.brief_llm = _BriefLLM()  # type: ignore[attr-defined]
    assert _upload(client, make_pdf()).json()["id"] == cid
    assert client.get(f"/api/campaigns/{cid}").json()["status"] == "draft"


def test_uploads_require_the_right_type(client: TestClient) -> None:
    r = client.post("/api/campaigns/pdf?file_name=a.pdf", content=make_pdf())
    assert r.status_code == 400
    cid = client.post("/api/campaigns", json={"name": "Main"}).json()["id"]
    png = {"Content-Type": "image/png"}
    url = f"/api/campaigns/{cid}/assets"
    assert client.put(f"{url}/logo", content=b"faux", headers=png).status_code == 400
    assert client.put(f"{url}/autre", content=_image(), headers=png).status_code == 404
    assert client.put(f"{url}/logo", content=_image(), headers=png).json()["has_logo"]
    assert client.get(f"{url}/logo").content.startswith(b"\x89PNG")
    assert client.get(f"{url}/end_card").status_code == 404


def _image(qr: str | None = None) -> bytes:
    from PIL import Image

    if qr:
        import cv2

        code = cv2.QRCodeEncoder.create().encode(qr)
        image = Image.fromarray(code).resize((600, 600), Image.Resampling.NEAREST)
        canvas = Image.new("RGB", (720, 1280), "white")
        canvas.paste(image, (60, 340))
        image = canvas
    else:
        image = Image.new("RGB", (400, 200), "magenta")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


# --------------------------------------------------------------------------- textes et contrôle


def _texts(brief: cb.Brief, private: list[str] | None = None) -> dict:
    plan = hp.validate_plan(
        _llm_plan(hashtags=["#ad", "#fun"]), rush=10, max_seconds=60, file_name="Candy King"
    )
    if private:
        plan.caption += f" {private[0]}"
    profile = {
        "mention": brief.mention,
        "cta": brief.cta,
        "hashtags": brief.hashtags,
        "campaign": {"brief": brief.model_dump(), "private_urls": private or []},
    }
    return hp.build_publication(plan, profile, generated=True)


def test_each_platform_gets_its_own_text() -> None:
    brief, _ = cb.to_brief(_parsed(), *cb.read_pdf(make_pdf()))
    pub = _texts(brief, private=[SECRET])
    tiktok, instagram = pub["tiktok"]["caption"], pub["instagram"]["caption"]
    youtube = pub["youtube"]["description"]
    assert tiktok.startswith("@demo_tt\n") and instagram.startswith("@demo.ig\n")
    assert youtube.startswith("@Demo-yt\n") and PUBLIC in youtube
    assert PUBLIC not in tiktok + instagram
    for text in (tiktok, instagram, youtube):
        assert text.endswith("#ad") and text.count("#ad") == 1
        assert "private-clippers" not in text


def test_checklist_separates_fixed_manual_and_failed() -> None:
    brief, _ = cb.to_brief(_parsed(), *cb.read_pdf(make_pdf()))
    pub = _texts(brief)

    def run(**changes) -> dict[str, str]:  # type: ignore[no-untyped-def]
        state = {"language": "en", "logo": True, "end_card_seconds": 3.0, "qr": True}
        state |= {"private_urls": [SECRET], **changes}
        return {i["text"]: i["status"] for i in evaluate(brief, pub, **state)}

    good = run()
    auto = ("mention", "logo", "end_card", "hashtag", "link", "cta")
    assert all(good[f"Règle {k}"] == "fixed" for k in auto)
    assert good["Règle language"] == "ok" and good["Règle fake_engagement"] == "refused"
    assert good["Règle performance"] == "unverifiable" and good["Règle inconnu"] == "review"
    assert good["Règle private_link"] == "ok"
    brief.rules[7].kind = "rejection"  # interdiction des faux comptes, et non demande
    assert run()["Règle fake_engagement"] == "ok"
    brief.rules[4].text = "Lien complet dans la bio"
    assert run()["Lien complet dans la bio"] == "todo"
    bad = run(language="fr", logo=False, qr=False)
    assert {bad[f"Règle {k}"] for k in ("language", "logo", "end_card")} == {"failed"}
    pub["tiktok"]["caption"] = "rien"
    broken = run()
    assert {broken[f"Règle {k}"] for k in ("mention", "hashtag", "cta")} == {"failed"}


@requires_ffmpeg
def test_short_applies_the_campaign(
    client: TestClient, migrated: Settings, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    import cv2

    client.app.state.brief_llm = _BriefLLM()  # type: ignore[attr-defined]
    c = client.get(f"/api/campaigns/{_upload(client, make_pdf()).json()['id']}").json()
    make_test_video(tmp_path / "r" / "Candy King.mp4", 9.0)
    body = {"folder": str(tmp_path / "r"), "files": ["Candy King.mp4"], "campaign_id": c["id"]}
    assert client.post("/api/rushes/shorts", json=body).status_code == 400  # fiche non validée

    png = {"Content-Type": "image/png"}
    for kind, data in (("logo", _image()), ("end_card", _image("https://demo.example/x"))):
        url = f"/api/campaigns/{c['id']}/assets/{kind}"
        assert client.put(url, content=data, headers=png).status_code == 200
    assert _save(client, c)["missing"] == []

    editor = _HookEditor(_llm_plan())
    worker = _worker(migrated, session_factory, editor)
    created = client.post("/api/rushes/shorts", json=body).json()[0]
    worker.run_once()
    r = client.get(f"/api/renders/{created['render_id']}").json()
    assert r["ready"], r["job_error"]
    assert r["duration_seconds"] == pytest.approx(11.0, abs=0.05)  # 8 s de clip + 3 s de fin
    assert abs(r["qc"]["measures"]["duration"] - 11.0) < 0.1
    sent = json.dumps(editor.content)
    assert "Steal eggs" in sent and "http" not in sent
    compliance = r["publication"]["compliance"]
    status = {i["text"]: i for i in compliance["items"]}
    assert compliance["campaign"] == "Dragon Demo"
    assert "QR code relu" in status["Règle end_card"]["detail"]
    assert not [i for i in compliance["items"] if i["status"] == "failed"]

    # Le logo (magenta) est visible au début, au milieu et sur l'écran de fin.
    video = cv2.VideoCapture(str(migrated.data_dir / "projects" / r["project_id"] / "renders"
                                 / r["id"] / "short.mp4"))  # fmt: skip
    for t in (0.1, 5.0, 10.5):
        video.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        blue, green, red = (int(v) for v in video.read()[1][420, 100])
        assert red > 180 and blue > 180 and green < 90
    video.release()

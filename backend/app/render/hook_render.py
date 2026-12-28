"""Rendu du style « accroche simple » : texte dessiné une seule fois (Pillow, émojis en couleur),
gameplay net et grand, aucun filtre lourd (ni flou, ni zoom, ni sous-titres animés)."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from app.adapters.media.ffmpeg import FfmpegTool, _tool
from app.adapters.types import CancelCheck, ProgressCallback
from app.render.ffmpeg_render import OUT_H, OUT_W, TARGET_LUFS, _run_in, measure_loudness
from app.render.hook_plan import Segment
from app.workers.errors import StepError

if TYPE_CHECKING:
    from PIL.ImageFont import FreeTypeFont

# Gameplay en 4:5 ; le texte occupe la bande du dessus, à l'abri des boutons des plateformes.
BOX_W, BOX_H, BOX_TOP = 1080, 1350, 340
TEXT_TOP, TEXT_BOTTOM = 130, BOX_TOP - 24
FULL_TEXT_TOP, FULL_TEXT_BOTTOM = 190, 420  # rush déjà vertical : texte sur l'image
TEXT_MAX_W = 940
FONT_SIZES = range(84, 47, -4)
PROGRESS_H = 8
TRUE_PEAK_LIMIT = 0.84  # -1,5 dBFS
MAX_GAIN_DB = 20.0

_EMOJI = re.compile(
    "((?:[\U0001f1e6-\U0001f1ff]{2})|(?:[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff]"
    "[\ufe0f\U0001f3fb-\U0001f3ff]*(?:\u200d[\U0001f000-\U0001faff\u2600-\u27bf]\ufe0f?)*))"
)


def is_vertical(src_w: int, src_h: int) -> bool:
    return src_w / max(src_h, 1) <= 0.65


# --------------------------------------------------------------------------- texte


def _font(names: tuple[str, ...], size: int) -> FreeTypeFont:
    from PIL import ImageFont

    root = Path("C:/Windows/Fonts") if sys.platform == "win32" else Path("/usr/share/fonts")
    for name in names:
        if (root / name).is_file():
            return ImageFont.truetype(str(root / name), size)
    raise StepError(f"Police introuvable : {', '.join(names)}")


def simple_emojis(text: str) -> str:
    """Émojis composés ramenés à leur premier symbole ; drapeaux retirés. Sans moteur de mise en
    forme avancée, ils s'afficheraient en morceaux."""
    text = re.sub("\u200d[^\\s\u200d]\ufe0f?", "", text)
    text = re.sub("[\ufe0f\U0001f3fb-\U0001f3ff\U0001f1e6-\U0001f1ff]", "", text)
    return " ".join(text.split())


def _runs(text: str) -> list[tuple[str, bool]]:
    return [(part, bool(_EMOJI.fullmatch(part))) for part in _EMOJI.split(text) if part]


def wrap_balanced(text: str, width: float, measure) -> list[str] | None:  # type: ignore[no-untyped-def]
    """Une ou deux lignes de longueurs proches ; None si le texte ne tient pas."""
    if measure(text) <= width * 0.72:
        return [text]
    words = text.split()
    options = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    options = [o for o in options if max(map(measure, o)) <= width]
    if options:
        return list(min(options, key=lambda o: max(map(measure, o))))
    return [text] if measure(text) <= width else None


def draw_hook(text: str, dst: Path, *, vertical: bool) -> dict[str, int]:
    """PNG transparent 1080×1920 avec le texte. Retourne sa zone réelle (contrôle qualité)."""
    from PIL import Image, ImageDraw

    text = simple_emojis(text)
    top, bottom = (FULL_TEXT_TOP, FULL_TEXT_BOTTOM) if vertical else (TEXT_TOP, TEXT_BOTTOM)
    image = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for size in FONT_SIZES:
        font = _font(("seguibl.ttf", "ariblk.ttf", "truetype/dejavu/DejaVuSans-Bold.ttf"), size)
        emoji = _font(("seguiemj.ttf", "truetype/dejavu/DejaVuSans-Bold.ttf"), int(size * 0.92))

        def measure(line: str, font=font, emoji=emoji) -> float:  # type: ignore[no-untyped-def]
            return sum((emoji if e else font).getlength(part) for part, e in _runs(line))

        lines = wrap_balanced(text, TEXT_MAX_W, measure)
        line_h = int(size * 1.18)
        if lines and line_h * len(lines) <= bottom - top:
            break
    else:
        raise StepError("Le texte est trop long pour tenir à l'écran : raccourcissez-le.")
    y = (top + bottom) // 2 - line_h * len(lines) // 2 if vertical else bottom - line_h * len(lines)
    first = y
    for line in lines:
        x = (OUT_W - measure(line)) / 2
        for part, is_emoji in _runs(line):
            f = emoji if is_emoji else font
            base = (x, y + size)  # ligne de base commune au texte et aux émojis
            if is_emoji:
                draw.text(base, part, font=f, anchor="ls", embedded_color=True)
            else:
                draw.text(
                    base,
                    part,
                    font=f,
                    anchor="ls",
                    fill="white",
                    stroke_width=6,
                    stroke_fill="black",
                )
            x += f.getlength(part)
        y += line_h
    box = image.getbbox()
    if box is None:
        raise StepError("Le texte de l'accroche est vide.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    image.save(dst)
    return {
        "left": box[0],
        "top": min(box[1], first),
        "right": box[2],
        "bottom": box[3],
        "font_size": size,
        "lines": len(lines),
    }


# --------------------------------------------------------------------------- éléments de marque

LOGO_BOX = (260, 120)  # taille maximale
LOGO_LEFT = 40
CARD_TOP = 160  # l'écran de fin commence sous le logo, qui reste visible


def add_logo(overlay: Path, logo: Path, *, vertical: bool) -> None:
    """Ajoute le logo au calque du texte : visible du début à la fin, écran de fin compris, en haut
    à gauche du gameplay (loin des boutons des plateformes et des textes centrés du jeu)."""
    from PIL import Image, ImageOps

    with Image.open(overlay) as base, Image.open(logo) as raw:
        image = base.convert("RGBA")
        mark = ImageOps.contain(raw.convert("RGBA"), LOGO_BOX)
        top = (FULL_TEXT_BOTTOM if vertical else BOX_TOP) + 20
        image.alpha_composite(mark, (LOGO_LEFT, top))
        image.save(overlay)


def draw_end_card(card: Path, dst: Path, *, vertical: bool) -> None:
    """Écran de fin entier (jamais rogné, QR code compris), aux dimensions de l'image montée."""
    from PIL import Image, ImageOps

    out_w, out_h = (OUT_W, OUT_H) if vertical else (BOX_W, BOX_H)
    top = FULL_TEXT_BOTTOM + CARD_TOP if vertical else CARD_TOP
    bottom = BOX_TOP + BOX_H if vertical else out_h
    canvas = Image.new("RGB", (out_w, out_h), "black")
    with Image.open(card) as raw:
        image = ImageOps.contain(raw.convert("RGBA"), (out_w - 40, bottom - top - 20))
    position = ((out_w - image.width) // 2, top + (bottom - top - image.height) // 2)
    canvas.paste(image, position, image)
    canvas.save(dst)


def read_qr(path: Path, at: float | None = None) -> str | None:
    """Contenu du QR code d'une image, ou d'une vidéo à l'instant ``at``."""
    import cv2
    import numpy as np

    if at is None:
        image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    else:
        video = cv2.VideoCapture(str(path))
        video.set(cv2.CAP_PROP_POS_MSEC, at * 1000)
        ok, image = video.read()
        video.release()
        image = image if ok else None
    if image is None:
        return None
    return cv2.QRCodeDetector().detectAndDecode(image)[0] or None


# --------------------------------------------------------------------------- ouverture


def opening_luma(source: Path, start: float, seconds: float, step: float) -> list[float]:
    """Luminosité moyenne (0-255) d'images régulières au début d'un passage."""
    import subprocess

    import numpy as np

    cmd = [_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error"]
    cmd += ["-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", str(source), "-an"]
    cmd += ["-vf", f"fps={1 / step:g},scale=32:18,format=gray", "-f", "rawvideo", "-"]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    data = np.frombuffer(proc.stdout, dtype=np.uint8)
    frames = data[: len(data) // 576 * 576].reshape(-1, 576)
    return [float(x) for x in frames.mean(axis=1)]


# --------------------------------------------------------------------------- son


def _atempo(speed: float) -> str:
    return f",atempo={speed:g}" if speed != 1.0 else ""


def mix_audio(
    source: Path, segments: list[Segment], workdir: Path, *, has_audio: bool
) -> dict[str, float | None]:
    """Son des passages gardés, avec micro-fondus aux coupes (aucun clic audible), puis mesure
    du volume pour appliquer UN gain fixe : la dynamique du jeu est conservée."""
    import subprocess

    total = sum(s.duration for s in segments)
    cmd = [_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-loglevel", "error"]
    if has_audio:
        for s in segments:
            cmd += ["-ss", f"{s.start:.3f}", "-t", f"{s.end - s.start:.3f}", "-vn"]
            cmd += ["-i", str(source)]
        chains = [
            f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo{_atempo(s.speed)},"
            f"apad,atrim=0:{s.duration:.4f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d=0.012,afade=t=out:st={max(s.duration - 0.012, 0):.4f}:d=0.012[a{i}]"
            for i, s in enumerate(segments)
        ]
        joined = "".join(f"[a{i}]" for i in range(len(segments)))
        graph = ";".join([*chains, f"{joined}concat=n={len(segments)}:v=0:a=1[a]"])
        cmd += ["-filter_complex", graph, "-map", "[a]"]
    else:
        cmd += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-c:a", "pcm_s16le", "hook_audio.wav"]
    proc = subprocess.run(
        cmd,
        cwd=workdir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if proc.returncode != 0:
        raise StepError("Préparation du son impossible.", technical=proc.stderr[-800:])
    return _leveling(workdir / "hook_audio.wav") if has_audio else {"lufs": None, "gain_db": 0.0}


def _leveling(path: Path) -> dict[str, float | None]:
    """Gain fixe qui amène le fichier à -14 LUFS (0 s'il est silencieux)."""
    lufs = measure_loudness(path)["integrated_lufs"]
    if lufs is None or lufs <= -60:
        return {"lufs": lufs, "gain_db": 0.0}
    return {"lufs": lufs, "gain_db": round(min(TARGET_LUFS - lufs, MAX_GAIN_DB), 2)}


def add_music(
    workdir: Path,
    track: Path,
    *,
    duration: float,
    payoff: float,
    game_gain_db: float,
    game_under_db: float,
) -> dict[str, float | None]:
    """Ajoute la musique au son du jeu. La musique mène ; le jeu reste ``game_under_db`` dessous,
    sauf autour de la chute où ses bruitages remontent un peu."""
    import numpy as np

    from app.audio import mix, music_sync

    sr = 48_000
    n = int(round(duration * sr))
    music = mix.read_audio(track, sr=sr)
    start, rise = music_sync.best_offset(music.mean(axis=0), sr, duration, payoff)
    part = music[:, int(start * sr) :][:, :n]
    if part.shape[1] < n:  # morceau plus court que le short
        part = mix.loop_to(music, n, sr, fade=0)
    mix.write_wav(workdir / "hook_music.wav", part, sr)
    level = _leveling(workdir / "hook_music.wav")
    part = music_sync.fade_edges(part, sr, 0.03, 0.35) * mix.db_to_gain(
        float(level["gain_db"] or 0)
    )
    game = mix.fit(mix.read_audio(workdir / "hook_audio.wav", sr=sr), n)
    quiet = np.full(n, mix.db_to_gain(game_gain_db - game_under_db), dtype=np.float32)
    boost = mix.db_to_gain(4.0) - 1
    t = np.arange(n, dtype=np.float32) / sr
    quiet *= 1 + boost * np.clip(1 - np.abs(t - payoff - 0.4) / 0.9, 0, 1)
    mix.write_wav(workdir / "hook_audio.wav", (part + game * quiet).astype(np.float32), sr)
    return {"start": start, "drop": rise, **_leveling(workdir / "hook_audio.wav")}


# --------------------------------------------------------------------------- image


def crop_box(src_w: int, src_h: int, out_w: int, out_h: int, focus_x: float) -> tuple[int, ...]:
    """Zone de la source au format de sortie, la plus grande possible, centrée sur l'action."""
    ratio = out_w / out_h
    w = min(src_w, int(src_h * ratio)) // 2 * 2
    h = min(src_h, int(src_w / ratio)) // 2 * 2
    x = int(min(max(src_w * focus_x - w / 2, 0), src_w - w)) // 2 * 2
    return w, h, x, (src_h - h) // 4 * 2


def filter_graph(
    segments: list[Segment],
    *,
    src_w: int,
    src_h: int,
    fps: float,
    gain_db: float,
    progress: bool,
    card_seconds: float = 0,
) -> str:
    """Entrées : un passage par segment, le PNG du texte, le son, puis l'écran de fin éventuel."""
    n = len(segments)
    vertical = is_vertical(src_w, src_h)
    out_w, out_h = (OUT_W, OUT_H) if vertical else (BOX_W, BOX_H)
    total = sum(s.duration for s in segments) + card_seconds
    parts = []
    for i, s in enumerate(segments):
        w, h, x, y = crop_box(src_w, src_h, out_w, out_h, s.focus_x)
        parts.append(
            f"[{i}:v:0]setpts=(PTS-STARTPTS)/{s.speed:g},fps={fps:g},crop={w}:{h}:{x}:{y},"
            f"scale={out_w}:{out_h}:flags=bicubic,setsar=1[v{i}]"
        )
    joined = "".join(f"[v{i}]" for i in range(n))
    pad = "" if vertical else f",pad={OUT_W}:{OUT_H}:0:{BOX_TOP}:black"
    if card_seconds > 0:
        parts.append(f"[{n + 2}:v]fps={fps:g},format=yuv420p,setsar=1[card]")
        joined += "[card]"
    clips = n + (card_seconds > 0)
    parts.append(f"{joined}concat=n={clips}:v=1:a=0{pad}[base]")
    last = "text" if progress else "v"
    end = "" if progress else ",format=yuv420p"
    parts.append(f"[base][{n}:v]overlay=0:0{end}[{last}]")
    if progress:
        y = OUT_H - PROGRESS_H if vertical else BOX_TOP + BOX_H
        parts.append(f"color=c=0xFFD000:s={OUT_W}x{PROGRESS_H}:r={fps:g}[bar]")
        parts.append(
            f"[text][bar]overlay=x='-w+w*t/{total:.3f}':y={y}:shortest=1,format=yuv420p[v]"
        )
    parts.append(
        f"[{n + 1}:a]volume={gain_db:g}dB,alimiter=limit={TRUE_PEAK_LIMIT}:level=disabled,"
        f"apad=whole_dur={total:.3f},afade=t=out:st={max(total - 0.12, 0):.3f}:d=0.12[a]"
    )
    return ";".join(parts)


def render_hook(
    *,
    source: Path,
    workdir: Path,
    segments: list[Segment],
    src_w: int,
    src_h: int,
    src_fps: float | None,
    gain_db: float,
    progress: bool,
    x264_preset: str,
    on_progress: ProgressCallback,
    check_cancel: CancelCheck,
    card_seconds: float = 0,
) -> tuple[Path, str]:
    """Retourne le fichier et l'encodeur utilisé : carte graphique, sinon processeur."""
    fps = min(src_fps or 30.0, 60.0)
    total = sum(s.duration for s in segments) + card_seconds
    inputs: list[str] = []
    for s in segments:
        inputs += ["-ss", f"{s.start:.3f}", "-t", f"{s.end - s.start:.3f}", "-an"]
        inputs += ["-i", str(source)]
    graph = filter_graph(
        segments,
        src_w=src_w,
        src_h=src_h,
        fps=fps,
        gain_db=gain_db,
        progress=progress,
        card_seconds=card_seconds,
    )
    card = ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{card_seconds:.3f}", "-i", "card.png"]
    encoders = {
        "h264_nvenc": ["-preset", "p5", "-rc", "vbr", "-cq", "24", "-b:v", "0", "-spatial-aq", "1"],
        "libx264": ["-preset", x264_preset, "-crf", "20"],
    }
    tmp, final = workdir / "short.tmp.mp4", workdir / "short.mp4"
    error: StepError | None = None
    for encoder, options in encoders.items():
        cmd = [_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", *inputs]
        cmd += ["-i", "hook.png", "-i", "hook_audio.wav", *(card if card_seconds > 0 else [])]
        cmd += ["-filter_complex", graph]
        cmd += ["-map", "[v]", "-map", "[a]", "-c:v", encoder, *options, "-profile:v", "high"]
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}"]
        cmd += ["-movflags", "+faststart", "-progress", "pipe:1", "-nostats"]
        cmd += ["-loglevel", "error", tmp.name]
        try:
            _run_in(FfmpegTool(), cmd, workdir, total, on_progress, check_cancel, tmp)
            tmp.replace(final)
            return final, encoder
        except StepError as exc:  # carte graphique absente ou occupée : essai sur processeur
            error = exc
    assert error is not None
    raise error

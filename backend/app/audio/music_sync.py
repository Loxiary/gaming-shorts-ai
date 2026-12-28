"""Choix du passage d'un morceau : la musique démarre fort et son « drop » tombe sur la chute.

Analyse simple et déterministe (numpy) : énergie des basses et énergie totale toutes les 20 ms.
Aucun modèle, aucune promesse : un morceau sans montée nette est seulement calé sur une attaque.
"""

from __future__ import annotations

import numpy as np

HOP = 0.02  # secondes
BASS_HZ = 160


def energy_curves(mono: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """(basses, total) en énergie, normalisées par leur 95e centile."""
    hop = max(int(sr * HOP), 1)
    size = hop * 3
    n = max((len(mono) - size) // hop, 0)
    if n == 0:
        return np.zeros(0), np.zeros(0)
    window = np.hanning(size)
    freqs = np.fft.rfftfreq(size, 1 / sr)
    bass, total = np.empty(n), np.empty(n)
    for a in range(0, n, 2000):  # par blocs : mémoire bornée sur un long morceau
        idx = np.arange(a, min(a + 2000, n))[:, None] * hop + np.arange(size)
        power = np.abs(np.fft.rfft(mono[idx] * window, axis=1)) ** 2
        bass[a : a + len(idx)] = np.sqrt(power[:, freqs <= BASS_HZ].sum(axis=1))
        total[a : a + len(idx)] = np.sqrt(power.sum(axis=1))
    return tuple(c / max(float(np.percentile(c, 95)), 1e-9) for c in (bass, total))  # type: ignore[return-value]


def _mean(curve: np.ndarray, start: np.ndarray, length: int) -> np.ndarray:
    """Moyenne glissante de ``length`` points à partir de chaque indice ``start``."""
    csum = np.concatenate([[0.0], np.cumsum(curve)])
    a = np.clip(start, 0, len(curve))
    b = np.clip(start + length, 0, len(curve))
    return (csum[b] - csum[a]) / max(length, 1)


def best_offset(mono: np.ndarray, sr: int, duration: float, payoff: float) -> tuple[float, float]:
    """(début dans le morceau, force de la montée sur la chute de 0 à 1)."""
    bass, total = energy_curves(mono, sr)
    span, hit = int(duration / HOP), int(payoff / HOP)
    last = len(bass) - span
    if last <= 0:
        return 0.0, 0.0
    offsets = np.arange(last)
    at = offsets + hit
    second = int(1.0 / HOP)
    rise = _mean(bass, at, second) - _mean(bass, at - second, second)
    # Attaque nette exactement sur la chute (coup de grosse caisse), à ±40 ms près.
    flux = np.maximum(np.diff(total, prepend=total[0]), 0)
    attack = flux[np.clip(at, 0, len(flux) - 1)]
    attack = attack / max(float(np.percentile(flux, 99)), 1e-9)
    opening = _mean(total, offsets, second)  # la première seconde doit déjà accrocher
    level = _mean(total, offsets, span)
    score = 1.5 * rise + 0.6 * np.minimum(attack, 1.5) + 0.8 * np.minimum(opening, 1.0) + level
    i = int(np.argmax(score))
    return round(i * HOP, 3), round(float(np.clip(rise[i], 0, 1)), 2)


def fade_edges(audio: np.ndarray, sr: int, fade_in: float, fade_out: float) -> np.ndarray:
    out = audio.copy()
    for seconds, side in ((fade_in, "in"), (fade_out, "out")):
        k = min(int(seconds * sr), out.shape[1])
        if k <= 0:
            continue
        ramp = np.linspace(0, 1, k, dtype=np.float32)
        if side == "in":
            out[:, :k] *= ramp
        else:
            out[:, -k:] *= ramp[::-1]
    return out

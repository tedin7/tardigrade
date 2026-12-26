#!/usr/bin/env python3
"""Original 112 BPM minimalist bio-telemetry / sonar IDM score for tardigrade v0.2.0.

100% procedural synthesis in pure Python + numpy + wave (zero external samples, CC0).
Distinct from clotwall's 150 BPM techno: built around warm Moog sub-bass, crystalline
sonar pings, rising ECG tension, stereo L->R laser sweep, crisp instrument clicks,
and an open F#m9 / A maj9 glass-pad resolution normalized to -14 LUFS.
"""
from __future__ import annotations

import json
import pathlib
import sys
import wave
import numpy as np

SR = 48000
DEFAULT_CUES = pathlib.Path("/tmp/tardigrade-video/cues.json")
DEFAULT_OUT = pathlib.Path("/tmp/tardigrade-video/score.wav")


def adsr(n: int, a: float, d: float, s: float, r_s: float) -> np.ndarray:
    na = max(1, int(a * SR))
    nd = max(1, int(d * SR))
    nr = max(1, int(r_s * SR))
    ns = max(0, n - na - nd - nr)
    env = np.concatenate([
        np.linspace(0.0, 1.0, na, endpoint=False),
        np.linspace(1.0, s, nd, endpoint=False),
        np.full(ns, s),
        np.linspace(s, 0.0, nr),
    ])
    if len(env) < n:
        env = np.pad(env, (0, n - len(env)))
    return env[:n]


def mix_at(buf: np.ndarray, sig: np.ndarray, t0: float, pan: float = 0.0, gain: float = 1.0):
    i0 = int(round(t0 * SR))
    if i0 >= len(buf) or i0 + len(sig) <= 0:
        return
    s0 = max(0, -i0)
    d0 = max(0, i0)
    length = min(len(sig) - s0, len(buf) - d0)
    if length <= 0:
        return
    # Constant-power pan (-1 left, +1 right)
    ang = (pan + 1.0) * 0.25 * np.pi
    gl, gr = np.cos(ang) * gain, np.sin(ang) * gain
    seg = sig[s0:s0 + length]
    if seg.ndim == 2:
        buf[d0:d0 + length, 0] += seg[:, 0] * gain
        buf[d0:d0 + length, 1] += seg[:, 1] * gain
    else:
        buf[d0:d0 + length, 0] += seg * gl
        buf[d0:d0 + length, 1] += seg * gr


def synth_thud(freq_hi=125.0, freq_lo=36.0, dur=0.28) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq_lo + (freq_hi - freq_lo) * np.exp(-t * 28.0)
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 11.0)
    click = np.random.default_rng(7).normal(0, 1, n) * np.exp(-t * 110.0) * 0.25
    return np.tanh((body + click) * 1.4) * 0.75


def synth_sonar(freq=880.0, dur=1.4) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.exp(-t * 3.8) * (1.0 - np.exp(-t * 240.0))
    tone = 0.7 * np.sin(2 * np.pi * freq * t) + 0.22 * np.sin(2 * np.pi * freq * 2.0 * t) * np.exp(-t * 7.0)
    tone += 0.08 * np.sin(2 * np.pi * freq * 3.01 * t) * np.exp(-t * 10.0)
    return tone * env


def synth_tick(hi=True) -> np.ndarray:
    n = int(0.045 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(13 if hi else 29)
    noise = rng.normal(0, 1, n)
    # High-pass via simple diff
    hp = np.diff(noise, prepend=0.0)
    if hi:
        hp = np.diff(hp, prepend=0.0)
    env = np.exp(-t * (140.0 if hi else 85.0))
    ping = np.sin(2 * np.pi * (4200.0 if hi else 1900.0) * t) * np.exp(-t * 180.0) * 0.35
    return (hp * 0.22 + ping) * env


def synth_sub_note(freq: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = adsr(n, 0.015, 0.12, 0.65, 0.12)
    sig = 0.78 * np.sin(2 * np.pi * freq * t) + 0.22 * np.tanh(1.5 * np.sin(2 * np.pi * freq * 2 * t))
    return sig * env


def synth_ecg_rise(dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    u = t / max(dur, 1e-6)
    f = 220.0 * (2.0 ** (1.75 * (u ** 2.1)))
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    pulse = 0.55 + 0.45 * np.sin(2 * np.pi * (3.5 + 7.0 * u) * t)
    sig = (0.65 * np.sin(ph) + 0.25 * np.sin(ph * 2.0)) * pulse
    env = np.minimum(1.0, t / 0.15) * (0.25 + 0.75 * (u ** 1.4))
    return sig * env * 0.42


def synth_laser_sweep(dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    u = t / max(dur, 1e-6)
    # Stereo panning left -> right with shimmering harmonic sweep
    f1 = 520.0 + 1480.0 * u
    f2 = 780.0 + 2100.0 * u
    ph1 = 2.0 * np.pi * np.cumsum(f1) / SR
    ph2 = 2.0 * np.pi * np.cumsum(f2) / SR
    rng = np.random.default_rng(99)
    air = np.diff(rng.normal(0, 1, n), prepend=0.0) * 0.10
    mono = (0.45 * np.sin(ph1) + 0.25 * np.sin(ph2) + air) * np.sin(np.pi * u) ** 0.5
    pan = np.linspace(-0.85, 0.85, n)
    ang = (pan + 1.0) * 0.25 * np.pi
    out = np.zeros((n, 2))
    out[:, 0] = mono * np.cos(ang) * 0.48
    out[:, 1] = mono * np.sin(ang) * 0.48
    return out


def synth_glass_pad(freqs: list[float], dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    env = adsr(n, 0.45, 0.5, 0.72, 1.3)
    for idx, f in enumerate(freqs):
        det = 1.0 + (idx - len(freqs) / 2.0) * 0.0018
        l = np.sin(2 * np.pi * f * det * t) + 0.2 * np.sin(2 * np.pi * f * 2.0 * det * t) * np.exp(-t * 0.8)
        r_sig = np.sin(2 * np.pi * f / det * t + 0.4) + 0.2 * np.sin(2 * np.pi * f * 2.0 / det * t) * np.exp(-t * 0.8)
        out[:, 0] += l
        out[:, 1] += r_sig
    out /= max(1, len(freqs))
    return out * env[:, None] * 0.55


def main():
    cues_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CUES
    out_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    sheet = json.loads(cues_path.read_text()) if cues_path.exists() else {"bpm": 112, "length": 26.0, "cues": []}
    length = float(sheet.get("length", 26.0))
    bpm = float(sheet.get("bpm", 112.0))
    beat = 60.0 / bpm  # ~0.5357 s
    n_total = int(round(length * SR))
    buf = np.zeros((n_total, 2), dtype=np.float64)

    # Subtle continuous deep-ocean ambient floor from 4.0s to 25.5s
    mix_at(buf, synth_glass_pad([73.42, 110.0, 220.0], 21.5), 4.0, gain=0.22)

    # 112 BPM minimalist IDM telemetry pulse (phases 2, 3, 5: 4.0-13.5s and 17.5-22.0s)
    sub_pattern = [73.42, 73.42, 82.41, 65.41]  # D2, D2, E2, C2
    step = 0
    t_cur = 4.0
    while t_cur < 22.0:
        in_laser = 13.5 <= t_cur < 17.5
        if not in_laser:
            # Soft pulse kick on beats 0, 2
            if step % 4 in (0, 2):
                mix_at(buf, synth_thud(95.0, 40.0, 0.22), t_cur, pan=0.0, gain=0.45)
            # Crisp micro-ticks on offbeats
            mix_at(buf, synth_tick(hi=(step % 2 == 1)), t_cur, pan=(-0.35 if step % 2 else 0.35), gain=0.35)
            mix_at(buf, synth_tick(hi=True), t_cur + beat * 0.5, pan=(0.45 if step % 2 else -0.45), gain=0.24)
            # Warm analog sub note every 2 beats
            if step % 2 == 0:
                f_sub = sub_pattern[(step // 2) % len(sub_pattern)]
                mix_at(buf, synth_sub_note(f_sub, beat * 1.85), t_cur, pan=0.0, gain=0.32)
        step += 1
        t_cur += beat

    # Exact visual cue-synced sound effects
    for c in sheet.get("cues", []):
        what = c.get("what")
        at = float(c.get("at", 0.0))
        d = float(c.get("d", 1.0))
        k = int(c.get("k", 0))
        if what == "thud":
            pan = [-0.55, -0.18, 0.18, 0.55][k % 4]
            mix_at(buf, synth_thud(135.0 - k * 8, 34.0, 0.30), at, pan=pan, gain=0.85)
        elif what == "sweep_clear":
            mix_at(buf, synth_laser_sweep(0.45), at, gain=0.75)
            mix_at(buf, synth_sonar(1174.66, 1.3), at + 0.12, pan=0.0, gain=0.48)  # D6
        elif what == "sonar_fan":
            for j, fq in enumerate([587.33, 739.99, 880.0, 1174.66]):
                mix_at(buf, synth_sonar(fq, 0.9), at + j * 0.15, pan=-0.6 + j * 0.4, gain=0.28)
        elif what == "sonar_return":
            mix_at(buf, synth_sonar(1479.98, 1.2), at, pan=0.0, gain=0.34)
        elif what == "ecg_rise":
            mix_at(buf, synth_ecg_rise(d), at, pan=0.0, gain=0.65)
        elif what == "ecg_lock":
            mix_at(buf, synth_thud(160.0, 48.0, 0.25), at, pan=0.0, gain=0.80)
            mix_at(buf, synth_sonar(1318.51, 1.4), at, pan=-0.25, gain=0.45)  # E6
            mix_at(buf, synth_sonar(1760.00, 1.2), at + 0.06, pan=0.25, gain=0.36)  # A6
        elif what == "laser_sweep":
            mix_at(buf, synth_laser_sweep(d), at, gain=0.95)
            mix_at(buf, synth_sonar(880.0, 0.8), at + d * 0.33, pan=-0.2, gain=0.22)
            mix_at(buf, synth_sonar(1174.66, 0.8), at + d * 0.66, pan=0.2, gain=0.24)
            mix_at(buf, synth_sonar(1479.98, 1.1), at + d, pan=0.6, gain=0.32)
        elif what == "quad_click":
            notes = [587.33, 739.99, 880.0, 1174.66]
            pan = [-0.4, 0.4, -0.4, 0.4][k % 4]
            mix_at(buf, synth_tick(hi=False), at, pan=pan, gain=0.85)
            mix_at(buf, synth_sonar(notes[k % 4], 0.75), at, pan=pan, gain=0.34)
        elif what == "finale_coalesce":
            mix_at(buf, synth_laser_sweep(1.1), at, gain=0.55)
        elif what == "finale_chord":
            # Open warm Dmaj9 glass resolution (D3, A3, E4, F#4, C#5)
            mix_at(buf, synth_glass_pad([146.83, 220.0, 329.63, 369.99, 554.37], 2.95), at, gain=0.72)
        elif what == "sonar_end":
            mix_at(buf, synth_sonar(1174.66, 1.75), at, pan=0.0, gain=0.40)

    # Gentle fade-out last 0.6s
    n_fade = int(0.6 * SR)
    buf[-n_fade:] *= np.linspace(1.0, 0.0, n_fade)[:, None]

    # Soft-clip + normalize to ~ -14 LUFS RMS proxy / -1.5 dBFS peak
    rms = float(np.sqrt(np.mean(buf ** 2)) + 1e-12)
    target_rms = 10 ** (-14.5 / 20.0)
    buf *= target_rms / rms
    buf = np.tanh(buf * 1.05) * 0.84

    pcm = np.clip(buf * 32767.0, -32767, 32767).astype(np.int16)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    peak_db = 20.0 * np.log10(float(np.max(np.abs(buf))) + 1e-12)
    print(f"{out_path}: {length:.2f}s, {SR}Hz stereo 16-bit, peak {peak_db:.2f} dBFS (112 BPM bio-telemetry)")


if __name__ == "__main__":
    main()

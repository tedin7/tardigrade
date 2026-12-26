#!/usr/bin/env python3
"""Original futuristic dark-synthwave / industrial speed-techno score for the tardigrade launch video.

100% procedural synthesis using pure Python + numpy + wave (no external samples, CC0).

Usage:
  python3 score.py                            # reads /tmp/tardigrade-video/cues.json -> /tmp/tardigrade-video/score.wav
  python3 score.py cues.json out.wav          # custom cue sheet and output WAV path
  python3 score.py stems                      # also writes per-bus stems next to score.wav
  python3 score.py cues.json out.wav stems    # custom paths + stems

150 BPM (beat = 0.4 s, bar = 1.6 s, length = 27.2 s).
Key: D Phrygian (D Eb F G A Bb C) resolving to triumphant D major at the climax.
"""
from __future__ import annotations

import json
import pathlib
import sys
import wave
import numpy as np

# ---------------------------------------------------------------- cue sheet & fallback

DEFAULT_CUES_PATH = pathlib.Path("/tmp/tardigrade-video/cues.json")
DEFAULT_OUT_PATH = pathlib.Path("/tmp/tardigrade-video/score.wav")

FALLBACK_SHEET = {
    "bpm": 150,
    "beat": 0.4,
    "length": 27.2,
    "cues": [
        {"what": "open_slam", "at": 0.0},
        {"what": "shield_hit", "at": 0.8},
        {"what": "flip_hit", "at": 1.6},
        {"what": "race_start", "at": 2.4, "d": 4.0},
        {"what": "race_win", "at": 2.62},
        {"what": "warp_enter", "at": 6.4, "d": 4.0},
        {"what": "callout", "at": 7.6, "k": 0},
        {"what": "callout", "at": 8.4, "k": 1},
        {"what": "callout", "at": 9.2, "k": 2},
        {"what": "shield_core", "at": 10.4, "d": 4.0},
        {"what": "coagulate", "at": 11.2, "k": 0},
        {"what": "coagulate", "at": 12.8, "k": 1},
        {"what": "weight_drop", "at": 14.4},
        {"what": "camera_pull", "at": 15.6, "d": 0.6},
        {"what": "mass_slam", "at": 16.2},
        {"what": "montage_hit", "at": 18.4, "k": 0},
        {"what": "montage_hit", "at": 19.2, "k": 1},
        {"what": "montage_hit", "at": 20.0, "k": 2},
        {"what": "montage_hit", "at": 20.8, "k": 3},
        {"what": "silence_riser", "at": 21.6, "d": 0.8},
        {"what": "finale_drop", "at": 22.4},
        {"what": "finale_resolve", "at": 24.0},
    ],
}


def parse_args(argv: list[str]) -> tuple[pathlib.Path, pathlib.Path, bool, bool]:
    write_stems = False
    pos: list[str] = []
    for arg in argv:
        if arg in ("stems", "--stems"):
            write_stems = True
        else:
            pos.append(arg)
    cues_path = pathlib.Path(pos[0]) if len(pos) >= 1 else DEFAULT_CUES_PATH
    out_path = pathlib.Path(pos[1]) if len(pos) >= 2 else DEFAULT_OUT_PATH
    used_fallback = False
    if not cues_path.exists():
        used_fallback = True
    return cues_path, out_path, write_stems, used_fallback


CUES_PATH, OUT_PATH, WRITE_STEMS, USED_FALLBACK = parse_args(sys.argv[1:])
if USED_FALLBACK:
    sheet = FALLBACK_SHEET
else:
    sheet = json.loads(CUES_PATH.read_text())

CUES: list[dict] = sheet.get("cues", FALLBACK_SHEET["cues"])
BEAT: float = float(sheet.get("beat", 0.4))
T: float = float(sheet.get("length", 27.2))
BAR: float = 4.0 * BEAT
E8: float = BEAT / 2.0
S16: float = BEAT / 4.0
S32: float = BEAT / 8.0


def find_cues(what: str) -> list[dict]:
    found = [c for c in CUES if c.get("what") == what]
    if not found:
        found = [c for c in FALLBACK_SHEET["cues"] if c["what"] == what]
    return sorted(found, key=lambda c: c["at"])


def one_cue(what: str) -> dict:
    return find_cues(what)[0]


def at_of(what: str) -> float:
    return float(one_cue(what)["at"])


# ---------------------------------------------------------------- engine & buses

SR = 48000
N = int(round(T * SR))
rng = np.random.default_rng(777)

BUSES = ("sub", "drums", "bass", "music", "lead", "fx", "clock", "hall", "room", "echo")
bus = {k: np.zeros((N, 2), dtype=np.float64) for k in BUSES}
pumps: list[tuple[float, float, float]] = []  # (at, depth, decay_s)


def tt(d: float) -> np.ndarray:
    return np.arange(max(1, int(round(d * SR))), dtype=np.float64) / SR


def hz(m):
    return 440.0 * 2.0 ** ((np.asarray(m, dtype=np.float64) - 69.0) / 12.0)


def two(s: np.ndarray) -> np.ndarray:
    return np.stack([s, s], axis=1) if s.ndim == 1 else s


def put(where: str, s: np.ndarray, at: float, vol: float = 1.0, pan: float = 0.0,
        hall: float = 0.0, room: float = 0.0, echo: float = 0.0) -> None:
    """Place a mono or stereo buffer onto a bus with equal-power panning and FX sends."""
    i = int(round(at * SR))
    buf = two(np.asarray(s, dtype=np.float64))
    if i < 0:
        buf = buf[-i:]
        i = 0
    if i >= N or len(buf) == 0:
        return
    buf = buf[: max(0, N - i)]
    if where == "sub":
        # Strictly mono center for clean low-end energy (<120 Hz)
        mono = buf.mean(axis=1, keepdims=True) * vol
        bus["sub"][i:i + len(mono)] += mono
        return
    angle = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * (np.pi / 4.0)
    g = np.array([np.cos(angle), np.sin(angle)], dtype=np.float64) * (1.41421356 * vol)
    scaled = buf * g
    bus[where][i:i + len(scaled)] += scaled
    if hall:
        bus["hall"][i:i + len(scaled)] += scaled * hall
    if room:
        bus["room"][i:i + len(scaled)] += scaled * room
    if echo:
        bus["echo"][i:i + len(scaled)] += scaled * echo


def back(where: str, s: np.ndarray, end_at: float, vol: float = 1.0, pan: float = 0.0,
         hall: float = 0.0, room: float = 0.0, echo: float = 0.0) -> None:
    """Place a sound so that its last sample lands at `end_at`."""
    put(where, s, end_at - len(s) / SR, vol=vol, pan=pan, hall=hall, room=room, echo=echo)


def env(d: float, a: float = 0.004, r: float = 0.05) -> np.ndarray:
    t = tt(d)
    att = np.clip(t / max(a, 1e-5), 0.0, 1.0)
    rel = np.clip((d - t) / max(r, 1e-5), 0.0, 1.0)
    return att * rel


def noise(d: float) -> np.ndarray:
    return rng.standard_normal(max(1, int(round(d * SR))))


def stereo_noise(d: float) -> np.ndarray:
    return rng.standard_normal((max(1, int(round(d * SR))), 2))


def drive(x: np.ndarray, k: float) -> np.ndarray:
    return np.tanh(x * k) / np.tanh(k)


def bitcrush(x: np.ndarray, bits: int = 5, hold: int = 8) -> np.ndarray:
    y = np.repeat(x[::hold], hold, axis=0)[: len(x)]
    q = float(2 ** bits)
    return np.round(y * q) / q


def mid_side_width(x: np.ndarray, width: float = 1.35) -> np.ndarray:
    m = 0.5 * (x[:, 0] + x[:, 1])
    s = 0.5 * (x[:, 0] - x[:, 1]) * width
    return np.stack([m + s, m - s], axis=1)


# ---------------------------------------------------------------- STFT spectral filters

def spectrum(x: np.ndarray, gain, size: int = 2048) -> np.ndarray:
    """Zero-phase/overlap-add STFT filter supporting time-varying gain(t, f)."""
    if x.ndim == 2:
        return np.stack([spectrum(x[:, 0], gain, size), spectrum(x[:, 1], gain, size)], axis=1)
    hop = size // 4
    w = np.hanning(size + 1)[:-1]
    pad_tail = size + hop
    y = np.concatenate([np.zeros(size), x, np.zeros(pad_tail)])
    k = (len(y) - size) // hop + 1
    if k <= 0:
        return x.copy()
    f = np.fft.rfftfreq(size, 1.0 / SR)
    t = (np.arange(k) * hop - size / 2.0) / SR
    fr = np.lib.stride_tricks.sliding_window_view(y, size)[::hop][:k] * w
    spec = np.fft.rfft(fr, axis=1)
    g = gain(t[:, None], f[None, :])
    fr = np.fft.irfft(spec * g, size, axis=1) * w
    out = np.zeros(len(y), dtype=np.float64)
    for j in range(4):
        part = fr[j::4]
        out[j * hop:j * hop + part.size] += part.reshape(-1)
    return out[size:size + len(x)] / 1.5


def low(fc, q: float = 0.0, steep: int = 4):
    fc_ = fc if callable(fc) else (lambda t: fc)

    def g(t, f):
        c = np.maximum(fc_(t), 20.0)
        r = np.maximum(f, 1.0) / c
        res = 1.0 + q * np.exp(-(np.log2(r) / 0.22) ** 2)
        return res / np.sqrt(1.0 + r ** (2 * steep))

    return g


def high(fc, steep: int = 3):
    fc_ = fc if callable(fc) else (lambda t: fc)

    def g(t, f):
        c = np.maximum(fc_(t), 1.0)
        return 1.0 / np.sqrt(1.0 + (c / np.maximum(f, 1.0)) ** (2 * steep))

    return g


def band(lo, hi, steep_lo: int = 3, steep_hi: int = 3, q: float = 0.0):
    a, b = high(lo, steep_lo), low(hi, q, steep_hi)
    return lambda t, f: a(t, f) * b(t, f)


def glide(*keys):
    xs = np.array([k[0] for k in keys], dtype=np.float64)
    ys = np.log(np.maximum([k[1] for k in keys], 1.0))
    return lambda t: np.exp(np.interp(t, xs, ys))


def lin(*keys):
    xs = np.array([k[0] for k in keys], dtype=np.float64)
    ys = np.array([k[1] for k in keys], dtype=np.float64)
    return lambda t: np.interp(t, xs, ys)


def sweep_phase(f0: float, f1: float, k: float, t: np.ndarray) -> np.ndarray:
    """Integral of exponential frequency glide from f0 to f1 at rate k."""
    return 2.0 * np.pi * (f1 * t + (f0 - f1) * (1.0 - np.exp(-t * k)) / k)


# ---------------------------------------------------------------- bandlimited oscillators & synths

def saw(f, n: int | None = None, phase: float | None = None) -> np.ndarray:
    """PolyBLEP bandlimited sawtooth oscillator."""
    if np.ndim(f) == 0:
        assert n is not None
        freq = np.full(n, float(f), dtype=np.float64)
    else:
        freq = np.asarray(f, dtype=np.float64)
    dt = np.clip(freq / SR, 1e-7, 0.49)
    p0 = rng.random() if phase is None else phase
    p = (np.cumsum(dt) + p0) % 1.0
    y = 2.0 * p - 1.0
    a = p < dt
    if np.any(a):
        u = p[a] / dt[a]
        y[a] -= u + u - u * u - 1.0
    b = p > 1.0 - dt
    if np.any(b):
        u = (p[b] - 1.0) / dt[b]
        y[b] -= u * u + u + u + 1.0
    return y


def pulse(f, n: int | None = None, duty: float = 0.5, phase: float | None = None) -> np.ndarray:
    """PolyBLEP bandlimited square/pulse wave via difference of two saws."""
    p0 = rng.random() if phase is None else phase
    return 0.5 * (saw(f, n, p0) - saw(f, n, (p0 + duty) % 1.0))


def supersaw(ms, d: float, detune: float = 0.22, voices: int = 7, width: float = 0.88) -> np.ndarray:
    """Wide stereo detuned supersaw stack for massive synthwave chords & stabs."""
    n = max(1, int(round(d * SR)))
    out = np.zeros((n, 2), dtype=np.float64)
    ms_list = list(ms)
    for m in ms_list:
        for v in range(voices):
            k = (v / max(voices - 1, 1) - 0.5) * 2.0
            cents = detune * k * (1.0 + 0.08 * rng.standard_normal())
            s = saw(hz(m + cents), n)
            pan = np.clip(k * width * ((-1) ** v), -1.0, 1.0)
            gl = np.cos((pan + 1.0) * np.pi / 4.0)
            gr = np.sin((pan + 1.0) * np.pi / 4.0)
            out[:, 0] += s * gl
            out[:, 1] += s * gr
    return out / np.sqrt(len(ms_list) * voices)


def reese_bass(m: float, d: float, cutoff_lo: float = 160.0, cutoff_hi: float = 1400.0,
               rate: float = 2.5, grit: float = 2.2) -> np.ndarray:
    """Growling stereo Reese/saw bass with rhythmic resonant lowpass movement (high-passed >95 Hz)."""
    n = max(1, int(round(d * SR)))
    f0 = float(hz(m))
    s_l = saw(f0 * 0.992, n) + 0.65 * saw(f0 * 1.008, n) + 0.45 * saw(f0 * 2.004, n)
    s_r = saw(f0 * 1.008, n) + 0.65 * saw(f0 * 0.991, n) + 0.45 * saw(f0 * 1.995, n)
    x = np.stack([s_l, s_r], axis=1) * 0.55
    x = drive(x, 1.45)

    def fc(t):
        lfo = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.clip(t, 0.0, d) * rate)
        return cutoff_lo + (cutoff_hi - cutoff_lo) * (lfo ** 1.35)

    x = spectrum(x, lambda t, f: high(95.0, 2)(t, f) * low(fc, q=1.55, steep=4)(t, f), 1024)
    return drive(x, grit) * env(d, 0.005, 0.035)[:, None]


def sub_tone(m: float, d: float, a: float = 0.004, r: float = 0.05, punch: float = 0.0) -> np.ndarray:
    """Clean mono sub-bass with optional subtle pitch punch and 2nd harmonic warmth."""
    t = tt(d)
    f = float(hz(m))
    if punch > 0:
        ph = sweep_phase(f * (1.0 + punch), f, 32.0, t)
    else:
        ph = 2.0 * np.pi * f * t
    sig = np.sin(ph) + 0.16 * np.sin(2.0 * ph)
    return drive(sig, 1.25) * env(d, a, r)


def cyber_arp_note(m: float, d: float = 0.14, cutoff: float = 4200.0, q: float = 1.4) -> np.ndarray:
    """Razor-sharp futuristic 16th-note cyberpunk arp voice."""
    n = max(1, int(round(d * SR)))
    f = float(hz(m))
    s = 0.72 * saw(f, n) + 0.52 * pulse(f * 1.003, n, duty=0.28) + 0.25 * saw(f * 2.005, n)
    t = tt(d)
    e = np.exp(-t * 14.0) * env(d, 0.002, 0.025)
    s = spectrum(s, low(glide((0.0, cutoff * 1.35), (d * 0.35, cutoff * 0.45), (d, 480.0)), q=q, steep=4), 512)
    return drive(s, 1.35) * e


def cyber_brass(ms, d: float, open_hi: float = 3800.0, a: float = 0.015, r: float = 0.25,
                dirt: float = 1.8) -> np.ndarray:
    """Massive dark-synthwave brass/supersaw chord."""
    s = supersaw(ms, d, detune=0.18, voices=7, width=0.92)
    s = spectrum(s, lambda t, f: high(115.0, 2)(t, f) * low(
        glide((0.0, 320.0), (max(a * 1.5, 0.02), open_hi), (d * 0.7, open_hi * 0.72), (d, open_hi * 0.35)),
        q=0.75, steep=4
    )(t, f), 2048)
    return drive(s, dirt) * env(d, a, r)[:, None]


def cyber_pad(ms, d: float, lo_fc: float = 380.0, hi_fc: float = 2100.0,
              a: float = 0.35, r: float = 0.55) -> np.ndarray:
    """Wide shimmering atmospheric cyber pad with gentle movement."""
    n = max(1, int(round(d * SR)))
    t = tt(d)
    s = supersaw(ms, d, detune=0.26, voices=6, width=0.95)
    s += 0.22 * supersaw([m + 12 for m in ms], d, detune=0.20, voices=3, width=0.98)
    s = spectrum(s, lambda t_, f: high(150.0, 2)(t_, f) * low(
        lambda tv: lo_fc + (hi_fc - lo_fc) * (0.5 - 0.5 * np.cos(2.0 * np.pi * np.clip(tv, 0.0, d) / max(d, 0.5))),
        q=0.55, steep=3
    )(t_, f), 2048)
    shimmer = 0.88 + 0.12 * np.sin(2.0 * np.pi * 4.2 * t)
    return s * (env(d, a, r) * shimmer)[:, None] * 0.72


def fm_chime(m: float, d: float = 1.2, ratio: float = 2.0, idx: float = 2.2, dec: float = 4.2) -> np.ndarray:
    """Crisp crystalline / laser-bell FM tone."""
    t = tt(d)
    f = float(hz(m))
    mod = idx * np.exp(-t * dec * 1.9) * np.sin(2.0 * np.pi * f * ratio * t)
    car = np.sin(2.0 * np.pi * f * t + mod) + 0.32 * np.sin(2.0 * np.pi * f * 3.0 * t) * np.exp(-t * dec * 2.5)
    return car * np.exp(-t * dec) * env(d, 0.001, 0.06)


def laser_sweep(f0: float = 3400.0, f1: float = 110.0, d: float = 0.36, mod_idx: float = 3.2) -> np.ndarray:
    """Futuristic FM laser sweep with stereo spread."""
    t = tt(d)
    ph = sweep_phase(f0, f1, 8.5 / max(d, 0.05), t)
    mod = mod_idx * np.exp(-t * 5.0 / d) * np.sin(ph * 1.618)
    s_l = np.sin(ph + mod)
    s_r = np.sin(ph * 1.007 + mod * 0.92)
    s = np.stack([s_l, s_r], axis=1) * env(d, 0.002, d * 0.35)[:, None]
    return drive(s, 1.4)


def radar_ping(m: float, d: float = 0.24, dissonant: bool = False) -> np.ndarray:
    """High-tech HUD lock-on radar chirp."""
    t = tt(d)
    f = float(hz(m))
    ratio = 1.414 if dissonant else 2.0
    sig = np.sin(2.0 * np.pi * f * t + 1.8 * np.exp(-t * 28.0) * np.sin(2.0 * np.pi * f * ratio * t))
    sig += 0.45 * np.sin(2.0 * np.pi * (f * (1.06 if dissonant else 1.5)) * t) * np.exp(-t * 16.0)
    return sig * np.exp(-t * 11.0) * env(d, 0.001, 0.03)


def glitch_burst(d: float = 0.16, bits: int = 4, hold: int = 10) -> np.ndarray:
    """Digital glitch tear burst for warp/polarity transitions."""
    t = tt(d)
    n = stereo_noise(d)
    mod = np.sin(2.0 * np.pi * np.cumsum(glide((0.0, 90.0), (d, 1900.0))(t)) / SR)
    raw = n * 0.55 + mod[:, None] * 0.65
    g = bitcrush(raw, bits=bits, hold=hold)
    g = spectrum(g, band(240.0, 9800.0), 512)
    chop = (np.sin(2.0 * np.pi * 46.0 * t) > -0.25).astype(np.float64)
    return drive(g, 1.8) * (env(d, 0.001, 0.025) * chop)[:, None]


def riser(d: float, m0: float = 40.0, m1: float = 84.0, bright: float = 11500.0,
          wobble: float = 12.0) -> np.ndarray:
    """Fierce upward cyber-pitch riser + breath noise."""
    t = tt(d)
    k = t / max(d, 1e-4)
    out = np.zeros((len(t), 2), dtype=np.float64)
    freqs = (0.0, -0.14, 0.16, 7.0, 12.06, 11.93)
    for i, off in enumerate(freqs):
        s = saw(hz(m0 + (m1 - m0) * (k ** 1.65) + off))
        out[:, i % 2] += s
        out[:, 1 - (i % 2)] += s * 0.35
    air = stereo_noise(d) * (k ** 1.8)[:, None] * 0.85
    out = spectrum(out * 0.55 + air, lambda t_, f: high(180.0)(t_, f) * low(
        glide((0.0, 320.0), (d, bright)), q=1.8, steep=4
    )(t_, f), 1024)
    trem = 0.72 + 0.28 * np.sin(2.0 * np.pi * np.cumsum(3.0 + wobble * (k ** 2.0)) / SR)
    return out * ((k ** 1.9) * trem * env(d, 0.008, 0.006))[:, None]


def whoosh(d: float, peak: float = 0.7, lo: float = 180.0, hi: float = 7800.0,
           q: float = 1.6, reverse: bool = False) -> np.ndarray:
    """Sweeping stereo gravitational air whoosh."""
    s = stereo_noise(d)
    top = d * peak
    fc = glide((0.0, hi if reverse else lo), (top, lo if reverse else hi), (d, lo * 1.4))
    s = spectrum(s, lambda t, f: high(lo * 0.55, 2)(t, f) * low(fc, q=q, steep=3)(t, f), 1024)
    k = tt(d) / max(d, 1e-4)
    shape = np.where(k < peak, (k / max(peak, 1e-3)) ** 2.2, np.clip((1.0 - k) / max(1.0 - peak, 1e-3), 0.0, 1.0) ** 1.8)
    return s * shape[:, None]


# ---------------------------------------------------------------- industrial drum machine

def cyber_kick(v: float = 1.0, body_hz: float = 46.0, d: float = 0.28) -> np.ndarray:
    """Punchy industrial 150 BPM speed-techno kick with crisp click."""
    t = tt(d)
    body = np.sin(sweep_phase(255.0, body_hz, 38.0, t)) * np.exp(-t * 8.2)
    punch = 0.55 * np.sin(sweep_phase(520.0, 120.0, 75.0, t)) * np.exp(-t * 26.0)
    click = 0.28 * spectrum(noise(d), band(1800.0, 8200.0), 512) * np.exp(-t * 290.0)
    sig = drive(body + punch, 2.35) * env(d, 0.0004, 0.035) + click
    return sig * v


def gated_snare(v: float = 1.0, d: float = 0.24, bright: float = 6800.0) -> np.ndarray:
    """Gated futuristic cyber snare/clap with stereo burst."""
    t = tt(d)
    tone = 0.72 * np.sin(sweep_phase(295.0, 148.0, 48.0, t)) * np.exp(-t * 22.0)
    n = stereo_noise(d)
    n = spectrum(n, band(620.0, bright, steep_lo=2, steep_hi=3), 512)
    clap = (
        0.9 * np.exp(-((t - 0.000) * 420.0) ** 2)
        + 0.75 * np.exp(-((t - 0.011) * 420.0) ** 2)
        + 0.85 * np.exp(-((t - 0.022) * 320.0) ** 2)
        + 0.72 * np.exp(-t * 16.5) * (t < 0.14)
    )
    gate_env = env(d, 0.0005, 0.03)
    return (tone[:, None] + n * 0.78 * clap[:, None]) * gate_env[:, None] * v


def hat_closed(v: float = 1.0, d: float = 0.065) -> np.ndarray:
    """Crisp metallic 16th-note closed hi-hat."""
    t = tt(d)
    sig = spectrum(noise(d), band(6200.0, 15500.0), 256)
    ring = sum(np.sin(2.0 * np.pi * f * t) for f in (3120.0, 4690.0, 6240.0, 8110.0)) * 0.08
    return (sig + ring) * np.exp(-t * 58.0) * env(d, 0.0005, 0.012) * v


def hat_open(v: float = 1.0, d: float = 0.22) -> np.ndarray:
    """Sizzling offbeat dark-synthwave open hi-hat."""
    t = tt(d)
    sig = spectrum(stereo_noise(d), band(5400.0, 16000.0), 512)
    return sig * (np.exp(-t * 14.5) * env(d, 0.001, 0.04))[:, None] * v


def cyber_crash(d: float = 2.0, dark: float = 11500.0) -> np.ndarray:
    t = tt(d)
    s = spectrum(stereo_noise(d), lambda t_, f: high(3000.0)(t_, f) * low(glide((0.0, dark), (d, 2200.0)))(t_, f), 1024)
    return s * (np.exp(-t * 2.35) * env(d, 0.001, 0.25))[:, None]


def seismic_boom(f0: float = 38.0, d: float = 2.2, dirt: float = 2.8) -> np.ndarray:
    """Colossal seismic sub-bass impact."""
    t = tt(d)
    sub = drive(np.sin(sweep_phase(f0 * 4.8, f0, 12.0, t)) * np.exp(-t * 1.65), dirt)
    sub *= env(d, 0.001, 0.35)
    rumble = spectrum(noise(d), low(680.0, steep=3), 1024) * np.exp(-t * 3.8) * 0.45
    return sub + rumble


def clock_tick(high_tick: bool = True, d: float = 0.055) -> np.ndarray:
    """Crisp mechanical stopwatch escapement tick/tock."""
    t = tt(d)
    f = 2850.0 if high_tick else 2120.0
    ping = np.sin(2.0 * np.pi * f * t) * np.exp(-t * 145.0)
    ping2 = 0.45 * np.sin(2.0 * np.pi * (f * 1.72) * t) * np.exp(-t * 220.0)
    snap = 0.65 * spectrum(noise(d), band(1400.0, 9500.0), 256) * np.exp(-t * 360.0)
    # tiny secondary mechanical click 14 ms later
    s = ping + ping2 + snap
    k = int(0.014 * SR)
    if k < len(s):
        t2 = t[: len(s) - k]
        s[k:] += 0.28 * np.sin(2.0 * np.pi * (f * 0.8) * t2) * np.exp(-t2 * 240.0)
    return s * env(d, 0.0003, 0.01)


def liquid_coagulate(m: float = 38.0, d: float = 1.15) -> np.ndarray:
    """Liquid-metal coagulation bass pulse with crystalline overtones."""
    t = tt(d)
    f = float(hz(m))
    # sweeping liquid metallic FM bass
    fm = 2.4 * np.sin(2.0 * np.pi * f * 2.01 * t) * np.exp(-t * 2.8)
    bass = drive(np.sin(sweep_phase(f * 1.8, f, 9.0, t) + fm), 1.9) * np.exp(-t * 2.2)
    bass = spectrum(bass, low(glide((0.0, 360.0), (0.18, 2200.0), (d, 480.0)), q=2.2, steep=4), 1024)
    # harmonic droplet shimmer
    out = two(bass) * 0.85
    for i in range(6):
        at = 0.08 + 0.14 * i
        if at < d - 0.1:
            bf = float(hz(m + 24 + (0, 3, 7, 10, 12, 19)[i]))
            bt = tt(0.22)
            bub = np.sin(2.0 * np.pi * bf * (bt + 0.5 * bt * bt / 0.22)) * np.exp(-bt * 16.0) * np.clip(bt * 600.0, 0.0, 1.0)
            p = 0.25 + 0.55 * (i % 2)
            k = int(at * SR)
            m_len = min(len(bub), len(out) - k)
            out[k:k + m_len, 0] += bub[:m_len] * (1.0 - p) * 0.28
            out[k:k + m_len, 1] += bub[:m_len] * p * 0.28
    return out * env(d, 0.005, 0.15)[:, None]


# ---------------------------------------------------------------- groove builders

def kick_hit(at: float, v: float = 1.0, duck_depth: float = 0.68, duck_len: float = 0.20,
             body_hz: float = 46.0) -> None:
    put("drums", cyber_kick(v, body_hz=body_hz), at, vol=0.95, pan=0.0, room=0.06)
    pumps.append((at, duck_depth * min(v, 1.2), duck_len))


def play_arp(start: float, end: float, notes_fn, step: float = S16, vol: float = 0.24,
             cutoff_fn=None, echo: float = 0.34, hall: float = 0.18, pan_amp: float = 0.72) -> None:
    """Vector-scheduled 16th-note cyberpunk arpeggio."""
    n_steps = int(round((end - start) / step))
    for i in range(max(0, n_steps)):
        t = start + i * step
        m = notes_fn(i, t)
        accent = 1.0 if (i % 4 == 0) else (0.82 if (i % 2 == 0) else 0.68)
        fc = cutoff_fn(i / max(n_steps - 1, 1)) if cutoff_fn else 3800.0
        pan = pan_amp * np.sin(i * 0.95)
        put("lead", cyber_arp_note(m, step * 1.15, cutoff=fc, q=1.5), t,
            vol=vol * accent, pan=pan, hall=hall, echo=echo)


# ---------------------------------------------------------------- composition

# D Phrygian palette (MIDI notes)
# D=38/50/62, Eb=39/51/63, F=41/53/65, G=43/55/67, A=33/45/57/69, Bb=34/46/58/70, C=36/48/60/72
# Climax D major: D=38, F#=42/54/66, A=45/57/69

open_slam = at_of("open_slam")
shield_hit = at_of("shield_hit")
flip_hit = at_of("flip_hit")
race_start_cue = one_cue("race_start")
race_start = float(race_start_cue["at"])
race_dur = float(race_start_cue.get("d", 4.0))
race_win = at_of("race_win")
warp_cue = one_cue("warp_enter")
warp_enter = float(warp_cue["at"])
warp_dur = float(warp_cue.get("d", 4.0))
callouts = find_cues("callout")
shield_core_cue = one_cue("shield_core")
shield_core = float(shield_core_cue["at"])
shield_core_dur = float(shield_core_cue.get("d", 4.0))
coagulates = find_cues("coagulate")
weight_drop = at_of("weight_drop")
cam_pull_cue = one_cue("camera_pull")
camera_pull = float(cam_pull_cue["at"])
camera_pull_dur = float(cam_pull_cue.get("d", 0.6))
mass_slam = at_of("mass_slam")
montage_hits = find_cues("montage_hit")
sil_cue = one_cue("silence_riser")
silence_riser = float(sil_cue["at"])
silence_dur = float(sil_cue.get("d", 0.8))
finale_drop = at_of("finale_drop")
finale_resolve = at_of("finale_resolve")

# ==== 0.0 - 2.4 : COLD CYBER IGNITION (open_slam, shield_hit, flip_hit)
put("sub", seismic_boom(42.0, 0.95, 2.2), open_slam, vol=0.92)
put("fx", laser_sweep(4200.0, 95.0, 0.42, 3.8), open_slam, vol=0.46, hall=0.22, echo=0.20)
put("music", cyber_brass([38, 45, 50, 53, 57, 62], 0.72, 4200.0, 0.004, 0.30, 1.9), open_slam, vol=0.38, hall=0.28)
put("fx", cyber_crash(1.1, 12000.0), open_slam, vol=0.18, hall=0.15)
# Instant 150 BPM driving cyber pulse
for i in range(int(round(race_start / BEAT))):
    t = open_slam + i * BEAT
    kick_hit(t, v=1.0 if i % 2 == 0 else 0.86, duck_depth=0.62, duck_len=0.18)
for i in range(int(round(race_start / S16))):
    t = open_slam + i * S16
    note = 38 if (i % 16 < 12) else 39  # D -> Eb Phrygian edge
    vel = 0.88 if (i % 4 == 2) else 0.56
    put("bass", reese_bass(note, S16 * 1.1, 190.0, 1550.0, rate=10.0, grit=2.0), t, vol=0.36 * vel)
    put("sub", sub_tone(note - 12 if note > 36 else note, S16 * 0.95, 0.003, 0.02), t, vol=0.40 * vel)
    if i >= 4 and i % 2 == 1:
        put("drums", hat_closed(0.65 if i % 4 == 3 else 0.42), t, vol=0.42, pan=0.22 * (-1) ** i, room=0.08)

# 0.8 shield_hit: plasma shield impact + gated cyber snare + sub drop
put("fx", fm_chime(86, 0.75, ratio=1.5, idx=3.8, dec=6.5), shield_hit, vol=0.30, pan=0.25, hall=0.35, echo=0.25)
put("fx", fm_chime(93, 0.65, ratio=2.41, idx=2.6, dec=8.0), shield_hit + 0.015, vol=0.22, pan=-0.25, hall=0.30)
put("drums", gated_snare(1.0, 0.28, 7800.0), shield_hit, vol=0.72, room=0.32, hall=0.22)
put("sub", seismic_boom(46.0, 0.48, 2.0), shield_hit, vol=0.65)
put("fx", glitch_burst(0.10, bits=5, hold=8), shield_hit + 0.05, vol=0.20, pan=0.35)

# 1.6 flip_hit: polarity invert glitch zap + double snare crack into the race
put("fx", laser_sweep(160.0, 3800.0, 0.16, 4.2), flip_hit - 0.04, vol=0.34, pan=-0.30, echo=0.20)
put("fx", laser_sweep(3900.0, 140.0, 0.24, 3.6), flip_hit, vol=0.40, pan=0.30, hall=0.18)
put("fx", glitch_burst(0.14, bits=4, hold=10), flip_hit, vol=0.36, pan=0.0, room=0.20)
put("drums", gated_snare(1.05, 0.24, 8800.0), flip_hit, vol=0.78, room=0.35, hall=0.20)
put("drums", gated_snare(0.65, 0.18, 9200.0), flip_hit + 0.20, vol=0.46, room=0.25)
back("fx", riser(0.58, 50.0, 74.0, 9500.0, wobble=10.0), race_start, vol=0.32)

# ==== 2.4 - 6.4 : RACE & ICONIC 0.22s WIN -> MECHANICAL CLOCK FREEZE
kick_hit(race_start, v=1.08, duck_depth=0.78, duck_len=0.22)
put("sub", seismic_boom(38.0, 0.55, 2.2), race_start, vol=0.70)
# Hyper-speed 16th-note cyberpunk arp for the sprint (2.4 -> 2.66) + accelerating riser
RACE_ARP = (62, 65, 69, 70, 74, 75, 74, 69)
play_arp(race_start, race_win + 0.04, lambda i, t: RACE_ARP[i % len(RACE_ARP)],
         step=S16 / 1.5, vol=0.32, cutoff_fn=lambda k: 2800.0 + 4200.0 * k, echo=0.22, hall=0.20)
put("fx", riser(0.22, 57.0, 86.0, 12000.0, wobble=16.0), race_start, vol=0.36)

# 2.62 race_win: ICONIC MOMENT — massive triumphant laser chime + sub slam!
put("sub", seismic_boom(36.7, 1.35, 2.4), race_win, vol=0.92)
kick_hit(race_win, v=1.1, duck_depth=0.82, duck_len=0.24, body_hz=42.0)
put("fx", cyber_crash(1.4, 13000.0), race_win, vol=0.22, hall=0.32)
# Triumphant bright D-major/fifth laser chime chord
for idx, (m, pan) in enumerate(((74, -0.35), (81, 0.35), (86, -0.15), (90, 0.25), (93, 0.0))):
    put("lead", fm_chime(m, 1.6, ratio=2.0, idx=2.8 - idx * 0.2, dec=3.0 + idx * 0.4),
        race_win + idx * 0.012, vol=0.30, pan=pan, hall=0.50, echo=0.38)
put("music", cyber_brass([50, 57, 62, 66, 69], 0.55, 5200.0, 0.005, 0.28, 1.5),
    race_win, vol=0.34, hall=0.38)

# Right after 2.62 -> INSTANT DROP into mechanical tick-tock clock + tense low pulse while 4 tools crawl!
clock_start = race_win + 0.18
clock_end = warp_enter - 0.10
step_idx = 0
t_cur = 2.80
while t_cur < clock_end:
    high_t = (step_idx % 2 == 0)
    pan = -0.52 if high_t else 0.52
    vol = 0.52 if (step_idx % 4 == 0) else 0.38
    put("clock", clock_tick(high_t), t_cur, vol=vol, pan=pan, room=0.45, echo=0.14)
    # tense low mechanical sub-pulse every beat (0.4s)
    if step_idx % 2 == 0:
        put("sub", sub_tone(38 if (step_idx % 8 < 6) else 39, 0.20, 0.008, 0.10), t_cur, vol=0.30)
        put("clock", cyber_kick(0.32, body_hz=54.0, d=0.18), t_cur, vol=0.30, pan=0.0, room=0.20)
    t_cur += E8
    step_idx += 1

# Tense low icy cyber pad slowly tightening behind the clock
put("music", cyber_pad([38, 45, 51, 57], warp_enter - clock_start, 240.0, 950.0, 0.45, 0.15),
    clock_start, vol=0.26, hall=0.42)
# Subtle tension riser into the warp_enter drop
back("fx", whoosh(0.85, 0.96, 180.0, 9800.0, 2.2), warp_enter - 0.06, vol=0.46)
back("fx", riser(0.75, 45.0, 78.0, 10800.0, wobble=12.0), warp_enter - 0.06, vol=0.34)
put("fx", glitch_burst(0.24, bits=4, hold=12), warp_enter - 0.26, vol=0.32, pan=0.0)

# ==== 6.4 - 10.4 : warp_enter — FULL-THROTTLE 150 BPM DARK-SYNTHWAVE DROP!
put("fx", glitch_burst(0.18, bits=4, hold=9), warp_enter, vol=0.44, hall=0.12)
put("fx", cyber_crash(1.8, 13000.0), warp_enter, vol=0.24, hall=0.22)
put("sub", seismic_boom(36.7, 0.9, 2.4), warp_enter, vol=0.80)


def warp_root(t: float) -> int:
    """D Phrygian aggressive bass progression across 6.4 -> 10.4."""
    rel = t - warp_enter
    if rel < 1.2:
        return 38  # D
    elif rel < 1.6:
        return 39  # Eb (Phrygian sting!)
    elif rel < 2.8:
        return 38  # D
    elif rel < 3.2:
        return 34  # Bb
    elif rel < 3.6:
        return 36  # C
    else:
        return 33  # A


n_warp_beats = int(round(warp_dur / BEAT))
for i in range(n_warp_beats):
    tb = warp_enter + i * BEAT
    kick_hit(tb, v=1.08 if (i % 4 == 0) else 0.98, duck_depth=0.76, duck_len=0.22, body_hz=45.0)
    # Offbeat sizzling open hi-hat
    put("drums", hat_open(0.68), tb + E8, vol=0.42, pan=0.25 if (i % 2 == 0) else -0.25, room=0.16)
    # Snare on 2 & 4
    if i % 2 == 1:
        put("drums", gated_snare(0.95, 0.22, 8400.0), tb, vol=0.72, room=0.30, hall=0.18)

for i in range(int(round(warp_dur / S16))):
    t = warp_enter + i * S16
    r = warp_root(t)
    # driving closed 16th hi-hats
    if i % 4 != 2:
        hv = 0.65 if (i % 4 == 0) else 0.42
        put("drums", hat_closed(hv), t, vol=0.42, pan=-0.28 + 0.56 * ((i % 3) / 2.0), room=0.05)
    # fierce growling sidechained Reese/saw bass
    put("bass", reese_bass(r, S16 * 1.15, 190.0, 2200.0 if (i % 2 == 1) else 1550.0, rate=10.0, grit=2.4),
        t, vol=0.44 if (i % 4 != 0) else 0.34)
    put("sub", sub_tone(r, S16 * 0.96, 0.002, 0.025), t, vol=0.46 if (i % 4 != 0) else 0.32)

# Razor-sharp 16th-note neon D-Phrygian synth arpeggio
WARP_ARP_PAT = (62, 65, 69, 63, 70, 69, 65, 74, 62, 65, 72, 74, 75, 74, 70, 69)
play_arp(warp_enter, shield_core,
         lambda i, t: WARP_ARP_PAT[i % len(WARP_ARP_PAT)] + (12 if (i % 16 in (7, 15)) else 0),
         step=S16, vol=0.28, cutoff_fn=lambda k: 2400.0 + 4800.0 * k, echo=0.38, hall=0.20, pan_amp=0.80)

# Callouts: radar lock-on chirps / HUD ping SFX (k=0 warning dissonant, k=1 mid, k=2 bright heroic triad)
for c in callouts:
    k = int(c.get("k", 0))
    at = float(c["at"])
    if k == 0:
        put("fx", radar_ping(87, 0.22, dissonant=True), at, vol=0.48, pan=-0.42, echo=0.34, hall=0.20)
        put("fx", radar_ping(81, 0.16, dissonant=True), at + 0.09, vol=0.32, pan=-0.25, echo=0.28)
    elif k == 1:
        put("fx", radar_ping(86, 0.24, dissonant=False), at, vol=0.48, pan=0.42, echo=0.34, hall=0.22)
        put("fx", radar_ping(79, 0.18, dissonant=False), at + 0.09, vol=0.34, pan=0.24, echo=0.28)
    else:
        for j, (m, pan) in enumerate(((86, -0.35), (90, 0.0), (93, 0.35))):
            put("fx", radar_ping(m, 0.30, dissonant=False), at + j * 0.045, vol=0.42, pan=pan, echo=0.38, hall=0.32)

# ==== 10.4 - 14.4 : shield_core — DEEP CINEMATIC FUTURISTIC GROOVE
CORE_CHORDS = [
    (38, [50, 57, 62, 65]),  # Dm
    (34, [46, 53, 58, 62]),  # Bb
    (41, [48, 53, 57, 60]),  # F
    (36, [48, 55, 60, 64]),  # C
]
put("sub", seismic_boom(38.0, 1.1, 2.0), shield_core, vol=0.68)
put("fx", cyber_crash(1.8, 9200.0), shield_core, vol=0.16, hall=0.28)

for i, (root, ch) in enumerate(CORE_CHORDS):
    tc = shield_core + i * (shield_core_dur / 4.0)
    cd = shield_core_dur / 4.0
    put("music", cyber_pad(ch, cd + 0.25, 320.0, 2200.0, 0.22, 0.35), tc, vol=0.44, hall=0.52)
    # resonant futuristic shield hum harmonic drone
    hum_f = float(hz(root + 24))
    ht = tt(cd)
    hum = (np.sin(2.0 * np.pi * hum_f * ht) + 0.35 * np.sin(2.0 * np.pi * hum_f * 1.5 * ht))
    hum *= (0.7 + 0.3 * np.sin(2.0 * np.pi * 3.0 * ht)) * env(cd, 0.12, 0.18)
    put("music", hum, tc, vol=0.13, pan=0.15 * (-1) ** i, hall=0.45)
    # deep pulsing sub-bass
    r_sub = root if root < 40 else root - 12
    put("sub", sub_tone(r_sub, cd * 0.96, 0.012, 0.08), tc, vol=0.52)
    put("bass", reese_bass(root, cd * 0.96, 160.0, 1150.0, rate=2.5, grit=1.75), tc, vol=0.34)

# Crisp futuristic hi-hats + syncopated groove kicks across shield_core
for i in range(int(round(shield_core_dur / BEAT))):
    t = shield_core + i * BEAT
    if i % 2 == 0 or i in (3, 7):
        kick_hit(t, v=0.92 if (i % 4 == 0) else 0.72, duck_depth=0.58, duck_len=0.22)
    if i % 4 == 2:
        put("drums", gated_snare(0.75, 0.22, 6200.0), t, vol=0.52, room=0.30, hall=0.26)
for i in range(int(round(shield_core_dur / S16))):
    t = shield_core + i * S16
    hv = 0.62 if (i % 4 == 0) else (0.36 if (i % 2 == 0) else 0.50)
    put("drums", hat_closed(hv), t, vol=0.34, pan=0.48 * np.sin(i * 1.15), room=0.09)

# Liquid-metal coagulate pulses (11.2, 12.8)
for idx, c in enumerate(coagulates):
    at = float(c["at"])
    m = 38.0 if idx == 0 else 41.0
    put("bass", liquid_coagulate(m, 1.15), at, vol=0.68, hall=0.22)
    put("sub", sub_tone(m, 0.75, 0.008, 0.22, punch=0.45), at, vol=0.52)
    # crystalline harmonic shimmer
    for j, note in enumerate((74, 81, 86) if idx == 0 else (77, 81, 84, 89)):
        put("lead", fm_chime(note, 1.25, ratio=2.0, idx=1.9, dec=3.2),
            at + 0.04 * j, vol=0.16, pan=-0.5 + 0.35 * j, hall=0.55, echo=0.42)

# ==== 14.4 - 18.4 : TINY 0.8 MB DROP -> CAMERA PULL -> 1,164 MB SEISMIC MASS SLAM
# 14.4 weight_drop: pure clean minimal crystal pluck
put("lead", fm_chime(86, 1.5, ratio=2.0, idx=1.2, dec=3.6), weight_drop, vol=0.36, pan=0.0, hall=0.58, echo=0.40)
put("lead", fm_chime(98, 1.1, ratio=3.0, idx=0.8, dec=5.2), weight_drop + 0.02, vol=0.16, pan=0.22, hall=0.60)
put("sub", sub_tone(38, 0.45, 0.01, 0.25), weight_drop, vol=0.26)
# Minimal breathing stillness before camera pull
put("music", cyber_pad([50, 57, 62], camera_pull - weight_drop + 0.3, 220.0, 680.0, 0.15, 0.4),
    weight_drop, vol=0.18, hall=0.55)

# 15.6 camera_pull (d=0.6): deep sweeping pitch-down gravitational whoosh
put("fx", whoosh(camera_pull_dur + 0.18, 0.72, 110.0, 6400.0, q=2.1, reverse=True),
    camera_pull, vol=0.62, hall=0.22)
put("fx", laser_sweep(1950.0, 42.0, camera_pull_dur, 2.2), camera_pull, vol=0.32, hall=0.20)
t_cp = tt(camera_pull_dur)
k_cp = t_cp / camera_pull_dur
grav = np.sin(sweep_phase(360.0, 40.0, 3.6 / camera_pull_dur, t_cp)) * env(camera_pull_dur, 0.04, 0.04)
put("sub", grav * (0.4 + 0.6 * k_cp), camera_pull, vol=0.50)

# 16.2 mass_slam: COLOSSAL SEISMIC SUB-BASS THUD (38 Hz + heavy distortion!)
put("sub", seismic_boom(38.0, 2.15, 3.4), mass_slam, vol=1.08)
kick_hit(mass_slam, v=1.18, duck_depth=0.88, duck_len=0.36, body_hz=38.0)
put("music", cyber_brass([26, 33, 38, 41, 45], 1.75, 1650.0, 0.02, 0.65, 3.2),
    mass_slam, vol=0.52, hall=0.45)
put("bass", reese_bass(26, 1.85, 110.0, 680.0, rate=1.5, grit=3.0), mass_slam, vol=0.54)
put("fx", spectrum(stereo_noise(1.3), low(glide((0.0, 2800.0), (1.3, 180.0)), q=0.9, steep=3), 1024)
    * (np.exp(-tt(1.3) * 2.5) * env(1.3, 0.002, 0.25))[:, None], mass_slam, vol=0.50, hall=0.35)
# Tiny lingering crystal reminder of the 0.8 MB drop
put("lead", fm_chime(98, 0.9, ratio=2.0, idx=0.9, dec=4.5), mass_slam + 0.35, vol=0.14, pan=-0.68, hall=0.55)

# ==== 18.4 - 21.6 : montage_hit — CRAZY HYPER-VELOCITY BUILDUP (D -> F -> G -> A)
STAB_CHORDS = [
    (38, [50, 57, 62, 65]),  # D (k=0)
    (41, [53, 57, 60, 65]),  # F (k=1)
    (43, [55, 58, 62, 67]),  # G (k=2)
    (45, [57, 61, 64, 69]),  # A (k=3)
]
for idx, c in enumerate(montage_hits):
    at = float(c["at"])
    k = int(c.get("k", idx))
    root, ch = STAB_CHORDS[min(k, len(STAB_CHORDS) - 1)]
    intensity = 0.85 + 0.14 * k
    # Stomping industrial kick (doubles faster each hit!)
    sub_hits = (0.0, 0.4) if k < 2 else (0.0, 0.2, 0.4, 0.6) if k == 2 else (0.0, 0.2, 0.4, 0.5, 0.6, 0.7)
    for j, off in enumerate(sub_hits):
        kick_hit(at + off, v=intensity * (1.0 if j == 0 else 0.78), duck_depth=0.65, duck_len=0.14,
                 body_hz=44.0 + k * 2.5)
    # Rising pitch cyber stabs
    put("music", cyber_brass([root, *ch], 0.62, 2600.0 + k * 900.0, 0.008, 0.18, 2.3),
        at, vol=0.38 * intensity, hall=0.25)
    put("bass", reese_bass(root, 0.76, 220.0 + k * 60.0, 1900.0 + k * 450.0, rate=10.0, grit=2.5),
        at, vol=0.44 * intensity)
    put("sub", sub_tone(root - 12 if root > 41 else root, 0.72, 0.004, 0.04), at, vol=0.46)
    # Glitch tear noise on each cut
    put("fx", glitch_burst(0.14, bits=4, hold=max(5, 10 - k)), at, vol=0.32 * intensity,
        pan=-0.45 if (k % 2 == 0) else 0.45, room=0.18)
    # Bright rising stab lead
    put("lead", fm_chime(ch[-1] + 12, 0.42, ratio=1.5, idx=2.6, dec=6.5), at,
        vol=0.24 * intensity, pan=0.35 * (-1) ** k, echo=0.25)

# Accelerating 32nd-note snare roll (20.0 -> 21.58)
roll_start = float(montage_hits[2]["at"]) if len(montage_hits) >= 3 else 20.0
roll_end = silence_riser - 0.02
t_r = roll_start
r_idx = 0
while t_r < roll_end:
    prog = (t_r - roll_start) / max(roll_end - roll_start, 0.1)
    step = (E8 * 0.5) if prog < 0.35 else (S16 if prog < 0.68 else S32)
    bright = 4200.0 + 7500.0 * prog
    vel = 0.28 + 0.78 * (prog ** 1.4)
    put("drums", gated_snare(vel, 0.09, bright=bright), t_r, vol=0.68,
        pan=0.55 * np.sin(r_idx * 1.3), room=0.22)
    t_r += step
    r_idx += 1

# Fierce buildup riser across montage
put("fx", riser(silence_riser - float(montage_hits[0]["at"]), 45.0, 82.0, 11800.0, wobble=14.0),
    float(montage_hits[0]["at"]), vol=0.40)

# ==== 21.6 - 22.4 : silence_riser — 0.35s DEAD SILENCE + 0.45s FIERCE RISER!
dead_end = silence_riser + 0.35
riser_dur = max(0.20, finale_drop - dead_end)
put("fx", riser(riser_dur, 50.0, 89.0, 13800.0, wobble=20.0), dead_end, vol=0.82, hall=0.14)
put("fx", whoosh(riser_dur + 0.02, 0.96, 260.0, 11800.0, q=1.5), dead_end, vol=0.46)
# Breath-like vocal formant air sweep on the last 0.45s
put("fx", spectrum(stereo_noise(riser_dur), band(750.0, 3200.0, q=1.8), 512)
    * (np.linspace(0.0, 1.0, int(round(riser_dur * SR))) ** 2.0)[:, None], dead_end, vol=0.34)
# Crisp double flam right before drop
put("drums", gated_snare(0.70, 0.06, 9500.0), finale_drop - 0.055, vol=0.48, room=0.15)
put("drums", gated_snare(1.05, 0.055, 11000.0), finale_drop - 0.02, vol=0.66, room=0.15)

# ==== 22.4 - 27.2 : finale_drop -> finale_resolve (Dm -> Bb -> C -> EUPHORIC D MAJOR!)
FINALE_SEGMENTS = [
    (finale_drop, 0.80, 38, [50, 57, 62, 65, 69]),        # D minor (0.8s)
    (finale_drop + 0.80, 0.40, 34, [46, 53, 58, 62, 65]), # Bb major (0.4s)
    (finale_drop + 1.20, 0.40, 36, [48, 55, 60, 64, 67]), # C major (0.4s)
]
# Explosive drop impact
put("sub", seismic_boom(36.7, 1.65, 2.5), finale_drop, vol=1.02)
put("fx", cyber_crash(2.4, 14000.0), finale_drop, vol=0.28, hall=0.35)
put("fx", laser_sweep(4800.0, 88.0, 0.35, 2.8), finale_drop, vol=0.30, hall=0.25)

for seg_at, seg_d, root, ch in FINALE_SEGMENTS:
    put("music", cyber_brass(ch, seg_d + 0.18, 5400.0, 0.012, 0.22, 1.85), seg_at, vol=0.48, hall=0.42)
    put("music", supersaw([m + 12 for m in ch[:3]], seg_d + 0.14, detune=0.22, voices=7, width=0.95)
        * env(seg_d + 0.14, 0.01, 0.16)[:, None], seg_at, vol=0.20, hall=0.46)
    put("bass", reese_bass(root, seg_d, 220.0, 2200.0, rate=5.0, grit=2.1), seg_at, vol=0.44)
    put("sub", sub_tone(root, seg_d, 0.005, 0.06), seg_at, vol=0.52)

# Driving climax beat (22.4 -> 24.0)
for i in range(int(round((finale_resolve - finale_drop) / BEAT))):
    tb = finale_drop + i * BEAT
    kick_hit(tb, v=1.12, duck_depth=0.72, duck_len=0.20, body_hz=45.0)
    put("drums", hat_open(0.75), tb + E8, vol=0.44, pan=0.32 * (-1) ** i, room=0.18)
    if i % 2 == 1:
        put("drums", gated_snare(1.0, 0.24, 9200.0), tb, vol=0.74, room=0.32, hall=0.26)
for i in range(int(round((finale_resolve - finale_drop) / S16))):
    t = finale_drop + i * S16
    if i % 4 != 2:
        put("drums", hat_closed(0.60 if (i % 4 == 0) else 0.38), t, vol=0.36, pan=0.38 * np.sin(i))

# 24.0 finale_resolve: EUPHORIC D MAJOR SUSTAIN fading cleanly to 27.2!
res_d = max(0.5, T - finale_resolve)
D_MAJ_WIDE = [50, 54, 57, 62, 66, 69, 74]  # D F# A D F# A D
kick_hit(finale_resolve, v=1.12, duck_depth=0.68, duck_len=0.28, body_hz=42.0)
put("sub", seismic_boom(36.7, min(res_d, 2.8), 1.9), finale_resolve, vol=0.88)
put("fx", cyber_crash(min(res_d, 2.8), 13500.0), finale_resolve, vol=0.24, hall=0.48)
put("music", cyber_brass([38, 45, 50, 54, 57, 62, 66], res_d, 5200.0, 0.015, res_d * 0.68, 1.55),
    finale_resolve, vol=0.48, hall=0.58)
put("music", cyber_pad(D_MAJ_WIDE, res_d, 480.0, 3600.0, 0.08, res_d * 0.72),
    finale_resolve, vol=0.46, hall=0.68)
put("sub", sub_tone(38, res_d - 0.12, 0.01, res_d * 0.62), finale_resolve, vol=0.48)

# Sparkling high cyber-arpeggio cascading across Dm -> Bb -> C -> D major!
def finale_arp_note(i: int, t: float) -> int:
    if t < finale_drop + 0.80:
        pat = (74, 77, 81, 86, 81, 77)
    elif t < finale_drop + 1.20:
        pat = (70, 74, 77, 82)
    elif t < finale_resolve:
        pat = (72, 76, 79, 84)
    else:
        pat = (74, 78, 81, 86, 90, 93, 90, 86)  # sparkling D major 9/arpeggio
    return pat[i % len(pat)]


play_arp(finale_drop, T - 0.9, finale_arp_note, step=S16, vol=0.26,
         cutoff_fn=lambda k: 5600.0 * (1.0 - 0.52 * k) + 1200.0, echo=0.48, hall=0.38, pan_amp=0.86)
# Final shimmering crystal bell chord at resolve
for j, (m, pan) in enumerate(((74, -0.4), (78, -0.15), (81, 0.15), (86, 0.4), (90, 0.0))):
    put("lead", fm_chime(m, min(2.8, res_d), ratio=2.0, idx=1.7, dec=1.55 + 0.25 * j),
        finale_resolve + j * 0.018, vol=0.22, pan=pan, hall=0.68, echo=0.42)


# ---------------------------------------------------------------- rooms, EQ, sidechain & master

def make_reverb(x: np.ndarray, d: float, dark: float, pre: float = 0.016, reflections: int = 6) -> np.ndarray:
    """Stereo FFT convolution reverb whose highs decay faster than lows."""
    n = int(round(d * SR))
    t = np.arange(n, dtype=np.float64) / SR
    size = 1 << int(np.ceil(np.log2(N + n + 4096)))
    out = np.zeros_like(x)
    pre_n = int(round(pre * SR))
    for c in (0, 1):
        ir_noise = rng.standard_normal(n)
        ir = spectrum(
            ir_noise,
            lambda t_, f: np.exp(-np.maximum(t_, 0.0) * 6.9 / d * (1.0 + np.maximum(f, 0.0) / dark))
            * high(190.0, 2)(t_, f),
            1024,
        ) * np.clip(t / 0.005, 0.0, 1.0)
        for j in range(reflections):
            pos = int((0.004 + 0.048 * rng.random()) * SR)
            if pos < n:
                ir[pos] += 1.2 * rng.choice((-1.0, 1.0)) * (0.78 ** j)
        ir = np.concatenate([np.zeros(pre_n), ir / max(np.sqrt(np.sum(ir ** 2)), 1e-9)])
        src = x[:, c] * 0.84 + x[:, 1 - c] * 0.16
        out[:, c] = np.fft.irfft(np.fft.rfft(src, size) * np.fft.rfft(ir, size), size)[:N]
    return out


def pingpong(x: np.ndarray, delay_s: float, taps: int = 5, feedback: float = 0.48) -> np.ndarray:
    out = np.zeros_like(x)
    s = x.copy()
    for i in range(1, taps + 1):
        k = int(round(delay_s * i * SR))
        if k >= N:
            break
        s = s[:, ::-1] * feedback
        out[k:] += s[:N - k]
    return spectrum(out, band(480.0, 5600.0, steep_lo=2, steep_hi=2), 1024)


def gate_silence(a: float, b: float, soft: float = 0.004) -> np.ndarray:
    """Hard zero gate from `a` to `b` with tiny cosine edges so no clicks occur."""
    t = np.arange(N, dtype=np.float64) / SR
    mask = np.ones(N, dtype=np.float64)
    in_g = (t >= a) & (t <= b)
    mask[in_g] = 0.0
    fade_in = (t >= a - soft) & (t < a)
    if np.any(fade_in):
        mask[fade_in] = 0.5 * (1.0 + np.cos(np.pi * (t[fade_in] - (a - soft)) / soft))
    fade_out = (t > b) & (t <= b + soft)
    if np.any(fade_out):
        mask[fade_out] = 0.5 * (1.0 - np.cos(np.pi * (t[fade_out] - b) / soft))
    return mask


# Build tight sidechain pump envelope
duck = np.ones(N, dtype=np.float64)
for at, depth, dec in pumps:
    i = int(round(at * SR))
    if i < 0 or i >= N:
        continue
    m = min(int(round(dec * SR)), N - i)
    k = np.arange(m, dtype=np.float64) / max(m, 1)
    env_p = 1.0 - depth * ((1.0 - k) ** 1.65)
    duck[i:i + m] = np.minimum(duck[i:i + m], env_p)
D = duck[:, None]

# Mix buses with stereo width on synths & mono discipline on sub
mix = {
    "sub": spectrum(bus["sub"], lambda t, f: high(28.0, 2)(t, f) * low(125.0, steep=4)(t, f), 2048) * (0.28 + 0.72 * D),
    "drums": bus["drums"],
    "bass": bus["bass"] * (0.30 + 0.70 * D),
    "music": mid_side_width(bus["music"], 1.38) * (0.35 + 0.65 * D),
    "lead": mid_side_width(bus["lead"], 1.42) * (0.55 + 0.45 * D),
    "fx": bus["fx"],
    "clock": bus["clock"],
    "hall": make_reverb(bus["hall"], 2.4, 5800.0, 0.015) * (0.32 + 0.68 * D) * 0.58,
    "room": make_reverb(bus["room"], 0.36, 7600.0, 0.004) * 0.55,
    "echo": pingpong(bus["echo"], 3.0 * S16, taps=5, feedback=0.46) * (0.45 + 0.55 * D) * 0.65,
}

# Bus EQ carving: remove 320 Hz boxiness, lift synth air, crisp drum transient snap
BOX_CUT = lambda f: 1.0 - 0.30 * np.exp(-(np.log2(np.maximum(f, 20.0) / 320.0) / 0.75) ** 2)
AIR_EQ = lambda t, f: BOX_CUT(f) * (1.0 + 0.72 / (1.0 + (3200.0 / np.maximum(f, 1.0)) ** 2)) * high(95.0, 2)(t, f)
DRUM_EQ = lambda t, f: (
    1.0
    + 0.48 * np.exp(-(np.log2(np.maximum(f, 20.0) / 2800.0) / 1.0) ** 2)
    + 0.55 / (1.0 + (7500.0 / np.maximum(f, 1.0)) ** 4)
    - 0.22 * np.exp(-(np.log2(np.maximum(f, 20.0) / 160.0) / 0.55) ** 2)
)
for k in ("music", "lead", "hall"):
    mix[k] = spectrum(mix[k], AIR_EQ, 2048)
mix["drums"] = spectrum(mix["drums"], DRUM_EQ, 2048)
mix["clock"] = spectrum(mix["clock"], high(900.0, 2), 1024)

LEVEL = {
    "sub": 0.96,
    "drums": 0.88,
    "bass": 0.92,
    "music": 1.48,
    "lead": 1.42,
    "fx": 0.94,
    "clock": 0.95,
    "hall": 1.08,
    "room": 1.15,
    "echo": 2.40,
}

# Dynamic automation ride (makes drops EXPLODE & race_win freeze feel razor-sharp)
RIDE = [
    (0.0, 0.2),
    (2.38, 0.4),
    (2.40, 1.2),
    (2.62, 1.6),
    (2.74, -2.5),    # dramatic pull-back after 0.22s win!
    (2.85, -3.5),
    (6.25, -2.2),
    (6.39, 0.5),
    (6.40, 2.0),     # FULL-THROTTLE warp_enter drop
    (10.35, 2.0),
    (10.40, 0.4),    # deep cinematic shield_core groove
    (14.35, 0.2),
    (14.40, -3.2),   # clean minimal 0.8 MB weight drop
    (15.58, -2.5),
    (16.18, 0.8),
    (16.20, 2.4),    # colossal 1,164 MB seismic mass slam
    (17.20, 0.2),
    (18.38, 0.5),
    (18.40, 1.2),    # montage buildup
    (21.55, 2.4),
    (21.60, 0.0),    # silence gate handles 21.60 - 21.95
    (22.38, 1.8),
    (22.40, 3.0),    # EUPHORIC CLIMAX DROP
    (24.00, 2.2),    # glowing D major resolve
    (25.40, 0.4),
    (27.20, -2.0),
]
ride_gain = 10.0 ** (np.interp(np.arange(N, dtype=np.float64) / SR,
                               [a for a, _ in RIDE], [b for _, b in RIDE]) / 20.0)

# Apply EXACT 0.35s DEAD SILENCE gate at 21.60 -> 21.95 + micro breath-gate before warp_enter
hush = (
    gate_silence(warp_enter - 0.08, warp_enter - 0.004, soft=0.004)
    * gate_silence(silence_riser + 0.004, dead_end - 0.004, soft=0.004)
)

# Extra -10 dB drop specifically on drums + bass during the mechanical tick-tock freeze (2.78 -> 6.30)
race_hold_mask = np.ones(N, dtype=np.float64)
t_all = np.arange(N, dtype=np.float64) / SR
in_hold = (t_all >= race_win + 0.16) & (t_all <= warp_enter - 0.10)
hold_db = np.where(in_hold, 10.0 ** (-10.0 / 20.0), 1.0)
# smooth 20 ms transitions
k_s = int(0.02 * SR)
win_s = np.hanning(k_s * 2 + 1)
win_s /= win_s.sum()
hold_smooth = np.convolve(np.pad(hold_db, k_s, mode="edge"), win_s, mode="valid")[:N]
mix["drums"] *= hold_smooth[:, None]
mix["bass"] *= hold_smooth[:, None]

# Sum all buses
out = sum(mix[k] * LEVEL[k] for k in mix) * (hush * ride_gain)[:, None]

# Enforce strict mono sub below 115 Hz on the summed master!
out_m = 0.5 * (out[:, 0] + out[:, 1])
out_s = 0.5 * (out[:, 0] - out[:, 1])
out_s = spectrum(out_s, high(115.0, 3), 2048)
out = np.stack([out_m + out_s, out_m - out_s], axis=1)


# ---------------------------------------------------------------- loudness & true-peak limiter

def loud_lufs(x: np.ndarray) -> float:
    """BS.1770-4 integrated loudness estimate in LUFS."""
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    w = 2j * np.pi * f
    f0 = 1681.974450955533
    w0 = 2.0 * np.pi * f0
    vh = 1.584864701130855
    vb = np.sqrt(vh)
    q = 0.7071752369554196
    shelf = (vh * w * w + vb * w0 / q * w + w0 * w0) / (w * w + w0 / q * w + w0 * w0)
    w1 = 2.0 * np.pi * 38.13547087602444
    cut = (w * w) / (w * w + w1 / 0.5003270373238773 * w + w1 * w1)
    flt = shelf * cut
    y = np.stack([np.fft.irfft(np.fft.rfft(x[:, c]) * flt, len(x)) for c in (0, 1)], axis=1)
    e = np.concatenate([[0.0], np.cumsum(np.sum(y ** 2, axis=1))])
    win, hop = int(0.4 * SR), int(0.1 * SR)
    if len(e) <= win:
        return -70.0
    blocks = (e[win::hop] - e[:-win:hop][: len(e[win::hop])]) / win
    blocks = blocks[blocks > 10.0 ** ((-70.0 + 0.691) / 10.0)]
    if not len(blocks):
        return -70.0
    rel_gate = np.mean(blocks) * (10.0 ** (-10.0 / 10.0))
    blocks = blocks[blocks > rel_gate]
    if not len(blocks):
        return -70.0
    return float(-0.691 + 10.0 * np.log10(np.mean(blocks)))


def glue_bus(x: np.ndarray, threshold: float = 0.28, ratio: float = 1.8) -> np.ndarray:
    """Gentle stereo bus glue compressor to keep synthwave dense and cohesive."""
    n = 480
    k = int(np.ceil(N / n))
    padded = np.pad(x, ((0, k * n - N), (0, 0)))
    rms = np.sqrt(np.mean(padded.reshape(k, n, 2) ** 2, axis=(1, 2)))
    env_r = np.zeros(k, dtype=np.float64)
    a = rms[0]
    for i in range(k):
        a += (rms[i] - a) * (0.35 if rms[i] > a else 0.06)
        env_r[i] = a
    g = np.minimum(1.0, (np.maximum(env_r, 1e-6) / threshold) ** (1.0 / ratio - 1.0))
    g_full = np.interp(np.arange(N), np.arange(k) * n, g)
    return x * g_full[:, None]


def true_peak_envelope(x: np.ndarray, oversample: int = 4) -> np.ndarray:
    """Estimate inter-sample peak via 4x zero-padded FFT in overlapping blocks."""
    n_len = len(x)
    blk = 65536
    hop = 32768
    peak = np.abs(x).max(axis=1)
    for start in range(0, n_len, hop):
        seg = x[start:start + blk]
        m = len(seg)
        if m < 64:
            continue
        m_up = m * oversample
        up_max = np.zeros(m, dtype=np.float64)
        for c in (0, 1):
            sp = np.fft.rfft(seg[:, c])
            sp_up = np.zeros(m_up // 2 + 1, dtype=np.complex128)
            sp_up[: len(sp)] = sp * oversample
            up = np.abs(np.fft.irfft(sp_up, m_up))
            up_max = np.maximum(up_max, up.reshape(m, oversample).max(axis=1))
        peak[start:start + m] = np.maximum(peak[start:start + m], up_max)
    return peak


def limit_true_peak(x: np.ndarray, ceiling: float, use_tp: bool = True) -> np.ndarray:
    """Soft-knee lookahead limiter protecting 4x oversampled true peaks."""
    tp = true_peak_envelope(x, oversample=4) if use_tp else np.abs(x).max(axis=1)
    n = 48
    k = int(np.ceil(N / n))
    p = np.pad(tp, (0, k * n - N)).reshape(k, n).max(axis=1)
    g = np.minimum(1.0, ceiling / np.maximum(p, 1e-9))
    g = np.lib.stride_tricks.sliding_window_view(np.pad(g, 6, mode="edge"), 13).min(axis=1)
    for i in range(1, k):
        g[i] = min(g[i], g[i - 1] + (1.0 - g[i - 1]) * 0.025)
    win = np.hanning(9)[1:-1]
    win /= win.sum()
    g = np.convolve(np.pad(g, 3, mode="edge"), win, mode="valid")
    g_full = np.interp(np.arange(N), (np.arange(k) + 0.5) * n, g)
    return x * g_full[:, None]


# High-pass master subsonic rumble (<26 Hz), glue, hit -14.0 LUFS with -1.65 dBTP ceiling
out = spectrum(out, high(26.0, 2), 4096)
out = glue_bus(out, threshold=0.30, ratio=1.85)

AIM_LUFS = -14.0
PEAK_CEIL = 10.0 ** (-1.65 / 20.0)
gain = 1.0
for _ in range(6):
    y = limit_true_peak(np.tanh(out * gain * 0.62) / 0.62, PEAK_CEIL, use_tp=False)
    cur_lufs = loud_lufs(y)
    gain *= 10.0 ** ((AIM_LUFS - cur_lufs) / 20.0)
y = limit_true_peak(np.tanh(out * gain * 0.62) / 0.62, PEAK_CEIL, use_tp=True)

# Re-assert crisp fade-out to zero at 27.2 s and keep exact silence during dead gap
end_fade = int(0.85 * SR)
y[-end_fade:] *= (np.linspace(1.0, 0.0, end_fade) ** 1.65)[:, None]
y *= hush[:, None]


def write_wav(path: pathlib.Path, data: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    dither = (rng.random(data.shape) - rng.random(data.shape)) / 65536.0
    pcm = (np.clip(data + dither, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


write_wav(OUT_PATH, y)
if WRITE_STEMS:
    for k in mix:
        write_wav(OUT_PATH.parent / f"stem_{k}.wav", np.tanh(mix[k] * LEVEL[k] * (hush * ride_gain)[:, None] * gain * 0.72))

src_label = "fallback" if USED_FALLBACK else str(CUES_PATH)
sample_peak_db = 20.0 * np.log10(max(float(np.abs(y).max()), 1e-12))
tp_db = 20.0 * np.log10(max(float(true_peak_envelope(y, 4).max()), 1e-12))
print(
    f"{OUT_PATH}: {len(y)/SR:.2f}s, {SR}Hz stereo 16-bit, "
    f"est {loud_lufs(y):.2f} LUFS, sample peak {sample_peak_db:.2f} dBFS, "
    f"est TP {tp_db:.2f} dBTP, gain {gain:.2f} (cues: {src_label})"
)

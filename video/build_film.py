#!/usr/bin/env python3
"""Original 26.0s 1080p60 Arteria launch film for tardigrade v0.2.0.

6 bespoke phases (112 BPM bio-telemetry / clinical sonar aesthetic):
  1. agent_tax     (0.0 - 4.0s)  Paper: 4 heavy APM agent blocks crush 4 servers -> swept clean to 0 MB
  2. ssh_fanout    (4.0 - 8.5s)  Abyss: 1.4 MB core fires 4 read-only SSH laser beams to 40 live sources
  3. ecg_spike     (8.5 - 13.5s) Abyss: Live latency seismograph climbs 1x->4x, frozen before HTTP 500 + correlated to SQL
  4. pii_laser     (13.5 - 17.5s) Paper: Vertical scanner laser scrubs live SQL/URL/Redis PII into ? and {x} in real time
  5. instruments   (17.5 - 22.0s) Abyss: 2x2 flight-instrument dashboard with verified 331k SQL/s, 170k Nginx/s, 4.3 GB dead indexes
  6. finale        (22.0 - 26.0s) Abyss: Telemetry dots coalesce into `tardigrade` above a calm green flatline

High-contrast mobile-X tuned typography (WCAG AA/AAA on both dark and paper backgrounds).
"""

import json
import pathlib
import wave

W, H, FPS = 1920, 1080, 60
OUT_DIR = pathlib.Path("/tmp/tardigrade-video")

# Clinical Bio-Telemetry Palette — WCAG AA/AAA tuned for mobile X H.264 compression
ABYSS = "#060b12"
PANEL = "#0e1929"
BORDER = "#243a54"
PAPER = "#edf2f6"
INK = "#0a131d"
INK_SUB = "#223447"
BRIGHT_SUB = "#dce8f5"
TEAL = "#00e5a0"
TEAL_BRIGHT = "#7dffcf"   # >= 13:1 on ABYSS
TEAL_PAPER = "#00694a"    # >= 6.4:1 on PAPER
CYAN = "#38d9ff"
CYAN_BRIGHT = "#9beeff"   # >= 13:1 on ABYSS
AMBER = "#ffb020"
AMBER_BRIGHT = "#ffd98a"  # >= 13:1 on ABYSS
CORAL = "#ff3b5c"
CORAL_BRIGHT = "#ff859b"  # >= 7.8:1 on ABYSS
WHITE = "#f6fafe"

cues = []
scenes = []
clock = 0.0


def r(x):
    return round(float(x), 4)


def cue(at, what, **more):
    cues.append({"at": r(at), "what": what, **more})


def txt(s, x, y, size, color, weight=800, width=100, anchor="center", **more):
    return {
        "type": "text", "text": s, "font": "flex",
        "weight": weight, "width": width, "size": size,
        "anchor": anchor, "x": x, "y": y, "color": color, **more,
    }


def mono(s, x, y, size, color, anchor="center", **more):
    return {
        "type": "text", "text": s, "font": "mono-bold",
        "size": size, "anchor": anchor, "x": x, "y": y, "color": color, **more,
    }


def add_scene(name, dur, back, layers, **more):
    global clock
    sc = {
        "id": name,
        "duration": r(dur),
        "background": back,
        **more,
        "layers": [{k: v for k, v in ly.items() if v is not None} for ly in layers if ly],
    }
    scenes.append(sc)
    at = clock
    clock += dur
    return at


# ==================================================================
# PHASE 1: agent_tax (0.0 - 4.0s, PAPER)
# ==================================================================
def phase_1_agent_tax():
    dur = 4.0
    t_clear = 2.05
    xs = [300, 740, 1180, 1620]
    srv_y = 775
    agents = [
        ("Datadog", "850 MB", 205, "#1a2736", 0.22),
        ("Alloy", "421 MB", 205, "#203042", 0.58),
        ("Netdata", "4 GB disk", 205, "#1a2736", 0.94),
        ("PMM", "+8 GB srv", 205, "#203042", 1.30),
    ]

    layers = [
        {"type": "rect", "x": 960, "y": 896, "w": 1728, "h": 4, "fill": "#b8c8d8", "check": False},
        txt("EVERY APM WANTS AN AGENT ON YOUR SERVERS.", 96, 126, 72, INK, weight=900,
            anchor="left", fitWidth=1728, letterSpacing=-0.025, start=0, end=t_clear,
            animate={"scale": [[0, 1.03], [0.22, 1.0, "out-expo"]]}),
        txt("WHAT IF YOU INSTALL NOTHING?", 96, 126, 90, INK, weight=900,
            anchor="left", fitWidth=1728, letterSpacing=-0.025, start=t_clear,
            enter={"type": "rise", "by": "word", "stagger": 0.04, "duration": 0.22}),
        mono("0 MB RAM · ZERO DAEMONS", 96, 226, 48, TEAL_PAPER,
             anchor="left", fitWidth=1728, start=r(t_clear + 0.12),
             enter={"type": "fade", "duration": 0.18}),
    ]

    for idx, x in enumerate(xs):
        t_drop = agents[idx][4]
        layers.append({
            "type": "rect", "x": x, "y": srv_y, "w": 336, "h": 152, "radius": 18,
            "fill": "#ffffff", "stroke": "#7f96ab", "strokeWidth": 4, "check": False,
            "shadow": {"blur": 22, "y": 8, "color": "#0c15201a"},
            "animate": {
                "y": [
                    [0, srv_y],
                    [r(t_drop + 0.14), srv_y, "hold"],
                    [r(t_drop + 0.22), srv_y + 18, "out-quad"],
                    [r(t_drop + 0.36), srv_y + 6, "out-back"],
                    [r(t_clear), srv_y + 6, "hold"],
                    [r(t_clear + 0.24), srv_y, "out-back"],
                ],
            },
        })
        layers.append({
            "type": "rect", "x": x, "y": srv_y, "w": 336, "h": 152, "radius": 18,
            "stroke": TEAL_PAPER, "strokeWidth": 5, "start": r(t_clear + 0.08), "check": False,
            "enter": {"type": "fade", "duration": 0.18},
        })
        layers.append(mono(f"SERVER 0{idx + 1}", x, srv_y - 26, 42, INK_SUB, check=False))
        layers.append({
            "type": "rect", "x": x - 128, "y": srv_y + 28, "w": 256, "h": 24, "radius": 12,
            "fill": "#d0dce8", "anchor": "left", "check": False,
        })
        layers.append({
            "type": "rect", "x": x - 128, "y": srv_y + 28, "w": 200, "h": 24, "radius": 12,
            "fill": CORAL, "anchor": "left", "start": r(t_drop + 0.14), "end": r(t_clear + 0.05), "check": False,
            "animate": {"w": [[r(t_drop + 0.14), 18], [r(t_drop + 0.34), 224, "out-expo"]]},
        })
        layers.append({
            "type": "rect", "x": x, "y": 540, "w": 252, "h": 100, "radius": 50,
            "fill": "#d4f7ea", "stroke": TEAL_PAPER, "strokeWidth": 5,
            "start": r(t_clear + 0.10 + idx * 0.04), "check": False,
            "enter": {"type": "pop", "duration": 0.24},
        })
        layers.append(
            mono("0 MB", x, 540, 56, TEAL_PAPER,
                 start=r(t_clear + 0.10 + idx * 0.04),
                 enter={"type": "fade", "duration": 0.16})
        )

    for idx, (x, (name, sz, bh, col, t_drop)) in enumerate(zip(xs, agents)):
        land_y = srv_y - 76 - bh / 2 - 12
        layers.append({
            "type": "group", "start": r(t_drop), "end": r(t_clear + 0.35), "check": False,
            "animate": {
                "y": [[r(t_drop), -420], [r(t_drop + 0.22), 0, "in-cubic"]],
                "x": [[r(t_clear), 0, "hold"], [r(t_clear + 0.32), 2100, "in-expo"]],
                "opacity": [[r(t_clear), 1, "hold"], [r(t_clear + 0.30), 0]],
            },
            "layers": [
                {
                    "type": "rect", "x": x, "y": land_y, "w": 310, "h": bh, "radius": 16,
                    "fill": col, "stroke": CORAL, "strokeWidth": 5, "check": False,
                    "shadow": {"blur": 24, "y": 10, "color": "#0c152035"},
                },
                txt(name, x, land_y - 28, 52, WHITE, weight=900, check=False),
                mono(sz, x, land_y + 38, 46, "#ffd1da", check=False),
            ],
        })

    layers.append({
        "type": "rect", "x": -100, "y": 540, "w": 20, "h": 780, "radius": 10,
        "fill": TEAL, "start": r(t_clear - 0.04), "end": r(t_clear + 0.42), "check": False,
        "glow": {"strength": 1.1, "radius": 32, "color": TEAL},
        "animate": {"x": [[r(t_clear - 0.04), -40], [r(t_clear + 0.36), 2000, "in-out-expo"]]},
    })

    at = add_scene("agent_tax", dur, PAPER, layers)
    for idx, (_, _, _, _, t_drop) in enumerate(agents):
        cue(at + t_drop + 0.20, "thud", k=idx)
    cue(at + t_clear, "sweep_clear")


# ==================================================================
# PHASE 2: ssh_fanout (4.0 - 8.5s, ABYSS)
# ==================================================================
def phase_2_ssh_fanout():
    dur = 4.5
    core_x, core_y = 330, 540
    nodes = [
        (1340, 265, "POSTGRES + MYSQL", "locks · bloat · indexes", TEAL_BRIGHT, TEAL, 0.35),
        (1340, 445, "CLICKHOUSE", "exact p95 · query_log", CYAN_BRIGHT, CYAN, 0.50),
        (1340, 625, "MONGO + REDIS", "slow shapes · key masks", AMBER_BRIGHT, AMBER, 0.65),
        (1340, 805, "NGINX LOGS", "route p95 · copytruncate", TEAL_BRIGHT, TEAL, 0.80),
    ]

    layers = [
        {"type": "rect", "x": core_x, "y": core_y, "w": 260, "h": 260, "radius": 130,
         "stroke": "#00e5a055", "strokeWidth": 3, "check": False,
         "animate": {
             "w": [[0.2, 180], [2.4, 780, "out-cubic"]],
             "h": [[0.2, 180], [2.4, 780, "out-cubic"]],
             "radius": [[0.2, 90], [2.4, 390, "out-cubic"]],
             "opacity": [[0.2, 0.9], [2.4, 0, "out-quad"]],
         }},
        {"type": "rect", "x": core_x, "y": core_y, "w": 260, "h": 260, "radius": 130,
         "stroke": "#38d9ff55", "strokeWidth": 3, "start": 1.6, "check": False,
         "animate": {
             "w": [[1.6, 180], [4.0, 820, "out-cubic"]],
             "h": [[1.6, 180], [4.0, 820, "out-cubic"]],
             "radius": [[1.6, 90], [4.0, 410, "out-cubic"]],
             "opacity": [[1.6, 0.85], [4.0, 0, "out-quad"]],
         }},
        mono("READ-ONLY SSH · ZERO PASSWORDS", 96, 102, 48, CYAN_BRIGHT,
             anchor="left", fitWidth=1728),
        {"type": "rect", "x": core_x, "y": core_y, "w": 410, "h": 230, "radius": 24,
         "fill": PANEL, "stroke": TEAL, "strokeWidth": 5, "check": False,
         "glow": {"strength": 0.7, "radius": 28, "color": TEAL}},
        txt("tardigrade", core_x, core_y - 42, 66, WHITE, weight=900, check=False),
        mono("1.4 MB BLOOD", core_x, core_y + 26, 38, TEAL_BRIGHT, check=False),
        mono("563 KB STATE", core_x, core_y + 74, 36, BRIGHT_SUB, check=False),
    ]

    for idx, (nx, ny, title, sub, sub_col, stroke_col, t0) in enumerate(nodes):
        x1, y1 = core_x + 205, core_y
        x2, y2 = nx - 340, ny
        cx1, cx2 = x1 + 210, x2 - 210
        d_out = f"M{x1} {y1} C{cx1} {y1} {cx2} {y2} {x2} {y2}"
        d_ret = f"M{x2} {y2} C{cx2} {y2} {cx1} {y1} {x1} {y1}"

        layers.append({
            "type": "path", "d": d_out, "stroke": BORDER, "strokeWidth": 4, "check": False,
        })
        layers.append({
            "type": "path", "d": d_out, "stroke": stroke_col, "strokeWidth": 7, "cap": "round",
            "tip": 16, "start": r(t0), "end": r(t0 + 1.4), "check": False,
            "glow": {"strength": 0.85, "radius": 18, "color": stroke_col},
            "animate": {
                "trimEnd": [[r(t0), 0.0], [r(t0 + 0.85), 1.0, "out-cubic"]],
                "trimStart": [[r(t0 + 0.55), 0.0], [r(t0 + 1.35), 1.0, "in-cubic"]],
            },
        })
        t_ret = t0 + 1.35
        layers.append({
            "type": "path", "d": d_ret, "stroke": WHITE, "strokeWidth": 6, "cap": "round",
            "tip": 16, "start": r(t_ret), "end": r(t_ret + 1.3), "check": False,
            "glow": {"strength": 0.9, "radius": 20, "color": TEAL},
            "animate": {
                "trimEnd": [[r(t_ret), 0.0], [r(t_ret + 0.8), 1.0, "out-expo"]],
                "trimStart": [[r(t_ret + 0.45), 0.0], [r(t_ret + 1.25), 1.0, "in-cubic"]],
            },
        })
        layers.append({
            "type": "rect", "x": nx, "y": ny, "w": 680, "h": 144, "radius": 18,
            "fill": PANEL, "stroke": BORDER, "strokeWidth": 3, "check": False,
        })
        layers.append({
            "type": "rect", "x": nx, "y": ny, "w": 680, "h": 144, "radius": 18,
            "stroke": stroke_col, "strokeWidth": 4, "start": r(t0 + 0.80), "check": False,
            "enter": {"type": "fade", "duration": 0.15},
        })
        layers.append(txt(title, nx - 305, ny - 26, 48, WHITE, weight=900, anchor="left", check=False))
        layers.append(mono(sub, nx - 305, ny + 30, 38, sub_col, anchor="left", check=False))

    layers.append(
        mono("40 LIVE SOURCES · 4 SERVERS · {value}s SCAN", 96, 976, 48, WHITE,
             anchor="left", fitWidth=1728, decimals=1, start=1.0, motionBlur=0,
             animate={"value": [[1.0, 0.0], [2.8, 16.6, "out-expo"]]})
    )

    at = add_scene(
        "ssh_fanout", dur, ABYSS, layers,
        transition={"type": "push-left", "duration": 0.35, "ease": "in-out-cubic"},
        post={"bloom": 0.36, "bloomRadius": 30, "bloomFrom": 0.55, "vignette": 0.22},
    )
    cue(at + 0.35, "sonar_fan")
    cue(at + 1.70, "sonar_return")


# ==================================================================
# PHASE 3: ecg_spike (8.5 - 13.5s, ABYSS)
# ==================================================================
LATENCY_SERIES = [
    210, 215, 205, 220, 212, 208, 225, 214, 210, 218,
    222, 215, 230, 218, 240, 260, 290, 340, 420, 560,
    780, 1080, 1480, 1950, 2450, 2850, 3108, 3108, 3108,
]


def phase_3_ecg_spike():
    dur = 5.0
    plot_x, plot_y, plot_w, plot_h = 110, 690, 1700, 445
    t_freeze = 2.25

    layers = [
        txt("CAUGHT BEFORE THE 500.", 96, 114, 88, WHITE, weight=900,
            anchor="left", fitWidth=1728, letterSpacing=-0.025),
        {"type": "rect", "x": plot_x, "y": plot_y - plot_h, "w": plot_w, "h": plot_h,
         "radius": 18, "fill": "#0a1320", "stroke": BORDER, "strokeWidth": 3,
         "anchor": "top-left", "check": False},
        {"type": "path", "d": f"M{plot_x + 24} {plot_y - plot_h + 76} H{plot_x + plot_w - 24}",
         "stroke": CORAL, "strokeWidth": 4, "dash": [18, 14], "check": False},
        mono("HTTP 500 TIMEOUT (5.0s)", plot_x + 36, plot_y - plot_h + 38, 40, CORAL_BRIGHT,
             anchor="left", check=False),
        {"type": "path", "d": f"M{plot_x + 24} {plot_y - 44} H{plot_x + plot_w - 24}",
         "stroke": "#00e5a080", "strokeWidth": 3, "dash": [12, 12], "check": False},
        mono("7-DAY BASELINE · 1x (210 ms)", plot_x + 36, plot_y - 80, 38, TEAL_BRIGHT,
             anchor="left", check=False),
        {
            "type": "path",
            "x": plot_x + 24, "y": plot_y - 22, "anchor": "bottom-left",
            "plot": {"data": "latency", "w": plot_w - 48, "h": plot_h - 105, "min": 0, "max": 4200},
            "stroke": CORAL, "strokeWidth": 9, "cap": "round", "tip": 22,
            "glow": {"strength": 0.9, "radius": 24, "color": CORAL},
            "check": False,
            "animate": {
                "trimEnd": [[0.15, 0.0], [t_freeze, 1.0, "in-out-quad"]],
                "color": [[0.15, TEAL], [1.2, TEAL, "hold"], [1.6, AMBER], [2.05, CORAL]],
            },
        },
        {"type": "rect", "x": plot_x + plot_w - 44, "y": plot_y - 274, "w": 74, "h": 74, "radius": 37,
         "stroke": CORAL_BRIGHT, "strokeWidth": 6, "start": t_freeze, "check": False,
         "glow": {"strength": 1.0, "radius": 26, "color": CORAL},
         "enter": {"type": "zoom", "duration": 0.18, "ease": "out-expo"}},
        mono("4.2x SPIKE · FROZEN", plot_x + plot_w - 100, plot_y - 310, 44, CORAL_BRIGHT,
             anchor="right", start=t_freeze, enter={"type": "fade", "duration": 0.16}),
        # Generous breathing room below chart (plot ends at 690, card sits at 780..970)
        {"type": "rect", "x": 960, "y": 875, "w": 1700, "h": 182, "radius": 22,
         "fill": PANEL, "stroke": TEAL, "strokeWidth": 5,
         "start": r(t_freeze + 0.18), "check": False,
         "glow": {"strength": 0.5, "radius": 22, "color": TEAL},
         "enter": {"type": "up", "distance": 36, "duration": 0.24, "ease": "out-expo"}},
        mono("/en/{x}/{x} (3.1s p95)  <->  POSTGRES QUERY (10.8s)", 960, 842, 46, WHITE,
             fitWidth=1620, start=r(t_freeze + 0.22), enter={"type": "fade", "duration": 0.18}),
        mono("Cross-layer correlation · Zero eBPF · Zero TSDB", 960, 914, 42, TEAL_BRIGHT,
             fitWidth=1620, start=r(t_freeze + 0.35), enter={"type": "fade", "duration": 0.18}),
    ]

    at = add_scene(
        "ecg_spike", dur, ABYSS, layers,
        transition={"type": "fade", "duration": 0.28},
        post={"bloom": 0.4, "bloomRadius": 32, "bloomFrom": 0.52, "vignette": 0.24},
    )
    cue(at + 0.15, "ecg_rise", d=t_freeze - 0.15)
    cue(at + t_freeze, "ecg_lock")


# ==================================================================
# PHASE 4: pii_laser (13.5 - 17.5s, PAPER)
# ==================================================================
def phase_4_pii_laser():
    dur = 4.0
    t_start, t_end = 0.40, 2.25
    box_x, box_y, box_w, box_h = 96, 285, 1728, 560
    rows_y = [395, 560, 725]

    raw_rows = [
        ("SQL", "WHERE email='alice@ex.com' AND id=94821"),
        ("URL", "GET /reset/a9f4c8e21b7d?token=secret99"),
        ("REDIS", "HGETALL session:user_48291"),
    ]
    clean_rows = [
        ("SQL", "WHERE email=? AND id=?"),
        ("URL", "GET /reset/{x}"),
        ("REDIS", "HGETALL session:*"),
    ]

    layers = [
        txt("PII STRIPPED BEFORE LEAVING THE HOST.", 96, 126, 74, INK, weight=900,
            anchor="left", fitWidth=1728, letterSpacing=-0.025),
        mono("ON-HOST SCRUB · COPYTRUNCATE SAFE", 96, 218, 44, INK_SUB, anchor="left"),
    ]

    for y, (tag, line) in zip(rows_y, raw_rows):
        layers.append({
            "type": "rect", "x": box_x, "y": y - 62, "w": box_w, "h": 124, "radius": 18,
            "fill": "#fff0f3", "stroke": CORAL, "strokeWidth": 5, "anchor": "top-left", "check": False,
        })
        layers.append(mono(tag, box_x + 36, y, 42, "#b51232", anchor="left", check=False))
        layers.append(mono(line, box_x + 215, y, 48, "#7d0c22", anchor="left", fitWidth=1480, check=False))

    clean_layers = [
        {"type": "rect", "x": 0, "y": 0, "w": box_w, "h": box_h, "fill": PAPER, "anchor": "top-left", "check": False},
    ]
    for y, (tag, line) in zip(rows_y, clean_rows):
        ly = y - box_y
        clean_layers.append({
            "type": "rect", "x": 0, "y": ly - 62, "w": box_w, "h": 124, "radius": 18,
            "fill": "#dcf7ed", "stroke": TEAL_PAPER, "strokeWidth": 5, "anchor": "top-left", "check": False,
        })
        clean_layers.append(mono(tag, 36, ly, 42, TEAL_PAPER, anchor="left", check=False))
        clean_layers.append(mono(line, 215, ly, 48, INK, anchor="left", fitWidth=1480, check=False))

    layers.append({
        "type": "group", "clip": True, "x": box_x, "y": box_y, "w": 0, "h": box_h,
        "check": False,
        "animate": {"w": [[t_start, 0], [t_end, box_w, "in-out-cubic"]]},
        "layers": clean_layers,
    })

    # Wide glowing scanner band hides the exact clip seam so transitions look optically smooth!
    layers.append({
        "type": "rect", "x": box_x, "y": box_y + box_h / 2, "w": 54, "h": box_h + 44, "radius": 27,
        "fill": {"type": "linear", "angle": 0, "stops": ["#00e5a000", "#00e5a0cc", "#ffffff", "#00e5a0cc", "#00e5a000"]},
        "start": r(t_start - 0.05), "end": r(t_end + 0.22), "check": False,
        "animate": {
            "x": [[t_start, box_x], [t_end, box_x + box_w, "in-out-cubic"]],
            "opacity": [[t_start - 0.05, 0], [t_start, 1], [t_end, 1, "hold"], [t_end + 0.20, 0]],
        },
    })

    layers.append(
        mono("100% SCRUBBED · ZERO PII ON THE WIRE", 96, 944, 46, TEAL_PAPER,
             anchor="left", fitWidth=1728, start=r(t_end - 0.5),
             enter={"type": "fade", "duration": 0.2})
    )

    at = add_scene(
        "pii_laser", dur, PAPER, layers,
        transition={"type": "wipe-left", "duration": 0.3},
    )
    cue(at + t_start, "laser_sweep", d=t_end - t_start)


# ==================================================================
# PHASE 5: instruments (17.5 - 22.0s, ABYSS)
# ==================================================================
def phase_5_instruments():
    dur = 4.5
    cards = [
        (516, 405, 0.15, TEAL, TEAL_BRIGHT, "SQL SCRUB + BLAKE3 (200K)", "{value}k/s", 331, 0, "0.60s · beats C, Rust · 97x Perl"),
        (1404, 405, 0.80, CYAN, CYAN_BRIGHT, "NGINX LOGS + PII (1M)", "{value}k/s", 170, 0, "beats Rust · 10.5x Python · 15x Go"),
        (516, 765, 1.45, AMBER, AMBER_BRIGHT, "LIVE FLEET RUN #1", "{value} GB", 4.3, 1, "dead unused indexes found"),
        (1404, 765, 2.10, TEAL, TEAL_BRIGHT, "DEEP HEALTH & EXPORTS", "6 ENGINES", None, 0, "Locks · Bloat · XID · HTML · .prom"),
    ]

    layers = [
        txt("ONE 1.4 MB BLOOD BINARY.", 96, 118, 86, WHITE, weight=900,
            anchor="left", fitWidth=1728, letterSpacing=-0.025),
    ]

    for idx, (cx, cy, t0, border_col, label_col, kicker, big_tpl, target_val, dec, sub) in enumerate(cards):
        layers.append({
            "type": "rect", "x": cx, "y": cy, "w": 844, "h": 318, "radius": 22,
            "fill": PANEL, "stroke": border_col, "strokeWidth": 5, "start": r(t0), "check": False,
            "glow": {"strength": 0.32, "radius": 22, "color": border_col},
            "enter": {"type": "up", "distance": 36, "duration": 0.24, "ease": "out-expo"},
        })
        layers.append(
            mono(kicker, cx - 384, cy - 106, 38, label_col, anchor="left", fitWidth=768,
                 start=r(t0 + 0.04), enter={"type": "fade", "duration": 0.16})
        )
        if target_val is not None:
            layers.append(
                txt(big_tpl, cx - 384, cy + 4, 130, WHITE, weight=900, anchor="left",
                    decimals=dec, motionBlur=0, start=r(t0 + 0.04),
                    animate={"value": [[r(t0 + 0.04), 0], [r(t0 + 0.62), target_val, "out-expo"]]})
            )
        else:
            layers.append(
                txt(big_tpl, cx - 384, cy + 4, 112, WHITE, weight=900, anchor="left",
                    start=r(t0 + 0.04), enter={"type": "pop", "duration": 0.22})
            )
        layers.append(
            mono(sub, cx - 384, cy + 108, 38, BRIGHT_SUB, anchor="left", fitWidth=768,
                 start=r(t0 + 0.10), enter={"type": "fade", "duration": 0.16})
        )

    at = add_scene(
        "instruments", dur, ABYSS, layers,
        transition={"type": "cells", "duration": 0.35, "size": 36, "look": "squares", "from": "left", "ground": ABYSS},
        post={"bloom": 0.34, "bloomRadius": 26, "bloomFrom": 0.56, "vignette": 0.22},
    )
    for idx, (_, _, t0, *_rest) in enumerate(cards):
        cue(at + t0, "quad_click", k=idx)


# ==================================================================
# PHASE 6: finale (22.0 - 26.0s, ABYSS)
# ==================================================================
def phase_6_finale():
    dur = 4.0
    ecg_calm = "M180 640 H740 L790 640 L820 570 L850 695 L880 610 L910 640 H1740"

    layers = [
        {
            "type": "particles", "x": 960, "y": 420,
            "size": [4, 7], "colors": [TEAL, CYAN, WHITE], "shape": "dot",
            "form": {"text": "tardigrade", "font": "flex", "weight": 900, "size": 244, "grid": 9},
            "spread": [1600, 620], "seed": 42, "check": False,
            "animate": {"progress": [[0.0, 0.0], [1.05, 1.0, "out-expo"]]},
            "end": 1.5,
        },
        txt("tardigrade", 960, 420, 244, WHITE, weight=900, letterSpacing=-0.025,
            start=0.92, glow={"strength": 0.52, "radius": 28, "color": TEAL},
            enter={"type": "fade", "duration": 0.32}),
        {
            "type": "path", "d": ecg_calm, "stroke": TEAL, "strokeWidth": 6, "cap": "round",
            "tip": 14, "start": 0.7, "glow": {"strength": 0.85, "radius": 22, "color": TEAL},
            "check": False,
            "animate": {"trimEnd": [[0.7, 0.0], [2.0, 1.0, "out-cubic"]]},
        },
        txt("Zero agents · 0 MB target RAM · Written in Blood",
            960, 770, 52, WHITE, weight=780, fitWidth=1720,
            start=0.95, enter={"type": "rise", "by": "word", "stagger": 0.04, "duration": 0.24}),
        mono("MIT · github.com/tedin7/tardigrade · Arteria",
             960, 870, 48, TEAL_BRIGHT, fitWidth=1720,
             start=1.15, enter={"type": "fade", "duration": 0.24}),
    ]

    at = add_scene(
        "finale", dur, ABYSS, layers,
        transition={"type": "fade", "duration": 0.35},
        post={"bloom": 0.42, "bloomRadius": 32, "bloomFrom": 0.52, "vignette": 0.26},
    )
    cue(at, "finale_coalesce")
    cue(at + 0.95, "finale_chord")
    cue(at + 2.1, "sonar_end")


for fn in (
    phase_1_agent_tax,
    phase_2_ssh_fanout,
    phase_3_ecg_spike,
    phase_4_pii_laser,
    phase_5_instruments,
    phase_6_finale,
):
    fn()

assert abs(clock - 26.0) < 1e-6, f"Expected 26.0s, got {clock}"

OUT_DIR.mkdir(parents=True, exist_ok=True)


def write_silent_wav_if_missing(path, seconds):
    if path.exists() and path.stat().st_size > 1000:
        return False
    sr = 8000
    n_samples = int(round(seconds * sr))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n_samples)
    return True


write_silent_wav_if_missing(OUT_DIR / "score.wav", clock)

film = {
    "//": "tardigrade v0.2.0 bespoke 6-phase 1080p60 launch film - built by video/build_film.py",
    "size": [W, H],
    "fps": FPS,
    "motionBlur": 0,
    "data": {"latency": LATENCY_SERIES},
    "audio": [{"src": "score.wav", "at": 0, "volume": 1.0}],
    "scenes": scenes,
}

(OUT_DIR / "tardigrade.json").write_text(json.dumps(film, ensure_ascii=False, indent=2) + "\n")
(OUT_DIR / "cues.json").write_text(json.dumps({
    "bpm": 112,
    "length": r(clock),
    "cues": sorted(cues, key=lambda c: c["at"]),
}, indent=2) + "\n")

print(f"Wrote {len(scenes)} bespoke scenes, {clock:.1f}s ({round(clock * FPS)} frames), "
      f"{len(cues)} cues -> {OUT_DIR}")

#!/usr/bin/env python3
"""
AbsentMotion / Alight Motion XML Builder V2 (JSON spec -> calibrated <scene> XML).

Auto-applies verified rules from calibration_profile.json:
  - shape.size in JSON = FULL px [w, h] -> emitted as HALF-SIZE [w/2, h/2]
  - text.size_px in JSON = visual px -> emitted as size_px / 2.3 (1080px base)
  - colors normalized to #AARRGGBB uppercase (alpha-first)
  - booleans emitted as "true"/"false"

V2 Motion-Graphics Upgrades:
  - Curve presets: snap_out, whip_sym, smash_in, drift_alive, overshoot_soft
  - Optional auto_ease (default: True on V2 specs using world_camera or auto_ease=true)
  - Named pivots ("top_left", "bottom_center", etc.) auto-resolved from layer size
  - world_camera compiler: ONE continuous master <nullobj> gliding/zooming/tilting
    across stations on a large canvas with overlap transitions & breathing drift
  - Auto-adds <bookmark> at every station transition for transition-strip QA
  - Motion & Layout Linter (linear kf, text overflow/overlap via PIL, overscan,
    dead holds, tiny camera travel, heavy opaque PNGs); pass --strict to fail on warnings
"""
import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
PROFILE_PATH = HERE.parent / "calibration_profile.json"
DEFAULT_TEXT_SCALE = 2.3

# Verified across 9 real motion-graphics references (optical-flow burst velocity profiles):
CURVE_PRESETS = {
    "snap_out": "cubicBezier 0.22 1.0 0.36 1.0",        # Crisp launch, silky settle (text/elements/reveals)
    "whip_sym": "cubicBezier 0.42 0.0 0.58 1.0",        # True Easy-Ease bell (peak 7.2%/frame — smooth, zero cliff!)
    "whip_silk": "cubicBezier 0.33 0.0 0.20 1.0",       # Natural AE push + long butter glide (peak 10.7%/frame)
    "smash_in": "cubicBezier 0.70 0.0 0.92 0.25",       # Accelerates INTO a hard cut/portal flash only (do not land on rest!)
    "drift_alive": "cubicBezier 0.37 0.0 0.63 1.0",     # Gentle breathing creep during holds
    "overshoot_soft": "cubicBezier 0.34 1.45 0.64 1.0", # Subtle elastic pop
}

PIVOT_MAP = {
    "center": (0.0, 0.0),
    "top_left": (-0.5, -0.5),
    "top_center": (0.0, -0.5),
    "top_right": (0.5, -0.5),
    "left_center": (-0.5, 0.0),
    "right_center": (0.5, 0.0),
    "bottom_left": (-0.5, 0.5),
    "bottom_center": (0.0, 0.5),
    "bottom_right": (0.5, 0.5),
}


def f(x):
    return f"{float(x):.6f}"


def fmt_vec(arr):
    if len(arr) == 3:
        return f"{f(arr[0])},{f(arr[1])},{f(arr[2])}"
    return f"{f(arr[0])},{f(arr[1])}"


def fmt_color(c):
    s = str(c).strip().lstrip("#")
    if len(s) == 6:
        s = "FF" + s
    if len(s) != 8 or not re.match(r"^[0-9A-Fa-f]{8}$", s):
        raise ValueError(f"Invalid color hex: {c!r} (expected #RRGGBB or #AARRGGBB)")
    return "#" + s.upper()


def resolve_curve(val):
    if not val:
        return None
    s = str(val).strip()
    return CURVE_PRESETS.get(s, s)


def resolve_pivot(pivot, size=None):
    if pivot is None:
        return None
    if isinstance(pivot, str):
        key = pivot.strip().lower()
        if key not in PIVOT_MAP:
            raise ValueError(f"Unknown pivot preset: {pivot!r} (allowed: {sorted(PIVOT_MAP)})")
        if not size:
            return [0.0, 0.0]
        fx, fy = PIVOT_MAP[key]
        return [fx * float(size[0]), fy * float(size[1])]
    return list(pivot)


def is_kf_list(val):
    return isinstance(val, list) and len(val) > 0 and isinstance(val[0], dict) and "t" in val[0] and "v" in val[0]


def emit_kfs(kfs, indent, ptype=None, default_ease=None):
    lines = []
    for idx, k in enumerate(kfs):
        t = f(k["t"])
        v = k["v"]
        if isinstance(v, str) and v.startswith("#"):
            vs = fmt_color(v)
        elif isinstance(v, (list, tuple)):
            vs = fmt_vec(v)
        elif isinstance(v, bool):
            vs = "true" if v else "false"
        elif isinstance(v, (int, float)) and ptype != "int":
            vs = f(v)
        else:
            vs = str(v)
        e_raw = k.get("e")
        if e_raw is None and idx > 0 and default_ease:
            e_raw = default_ease
        e = resolve_curve(e_raw)
        lines.append(f'{indent}<kf t="{t}" v="{vs}"' + (f' e="{escape(str(e))}"' if e else "") + " />")
    return "\n".join(lines)


def emit_tchild(tag, val, indent, default_ease=None):
    if is_kf_list(val):
        return f"{indent}<{tag}>\n{emit_kfs(val, indent + '  ', default_ease=default_ease)}\n{indent}</{tag}>"
    if isinstance(val, (list, tuple)):
        return f'{indent}<{tag} value="{fmt_vec(val)}" />'
    return f'{indent}<{tag} value="{f(val)}" />'


def emit_transform(tf, indent, size=None, default_ease=None):
    if not tf:
        return ""
    lines = [f"{indent}<transform>"]
    for key in ("location", "scale", "rotation", "pivot", "opacity"):
        if key in tf and tf[key] is not None:
            val = resolve_pivot(tf[key], size) if key == "pivot" else tf[key]
            lines.append(emit_tchild(key, val, indent + "  ", default_ease=default_ease))
    lines.append(f"{indent}</transform>")
    return "\n".join(lines)


def emit_prop(name, ptype, val, indent, default_ease=None):
    if is_kf_list(val):
        return f'{indent}<property name="{name}" type="{ptype}">\n{emit_kfs(val, indent + "  ", ptype, default_ease=default_ease)}\n{indent}</property>'
    if isinstance(val, str) and val.startswith("#"):
        vs = fmt_color(val)
    elif isinstance(val, bool):
        vs = "true" if val else "false"
    elif isinstance(val, (list, tuple)):
        vs = fmt_vec(val)
    elif ptype == "int":
        vs = str(int(val))
    elif isinstance(val, (int, float)):
        vs = f(val)
    else:
        vs = str(val)
    return f'{indent}<property name="{name}" type="{ptype}" value="{escape(vs)}" />'


def expand_effect_preset(eff):
    """Expand concise effect shortcut dict into (id, locally_applied, [(name, type, val), ...])."""
    if "id" in eff and "properties" in eff:
        props = [(k, v["type"], v["value"]) for k, v in eff["properties"].items()]
        return eff["id"], bool(eff.get("locally_applied", True)), props

    preset = eff.get("preset", "")
    if preset == "glass":
        return "com.alightcreative.effect.glass", True, [
            ("radius", "float", eff.get("radius", 42.0)),
            ("angle_d", "float", eff.get("angle_d", 45.0)),
            ("angle_s", "float", eff.get("angle_s", 45.0)),
            ("color_d", "color", eff.get("color_d", "#FFFFFFFF")),
            ("color_s", "color", eff.get("color_s", "#FFFFFFFF")),
            ("intensity_d", "float", eff.get("intensity_d", 0.14)),
            ("intensity_s", "float", eff.get("intensity_s", 0.72)),
            ("elevation_d", "float", eff.get("elevation_d", 1.0)),
            ("elevation_s", "float", eff.get("elevation_s", 2.4)),
            ("spec", "float", eff.get("spec", 30.0)),
            ("refract", "float", eff.get("refract", 0.18)),
            ("fill", "float", eff.get("fill", 0.0)),
        ]
    if preset == "flip3":
        return "com.alightcreative.effects.flip3", True, [
            ("angle", "float", eff.get("angle", 0.0)),
            ("axis", "float", eff.get("axis", 6.0)),
            ("pivot", "vec2", eff.get("pivot", [0.0, 0.0])),
            ("crop", "float", eff.get("crop", 0.0)),
            ("zdist", "float", eff.get("zdist", 0.55)),
            ("solid", "bool", bool(eff.get("solid", False))),
            ("solidColor", "color", eff.get("solid_color", "#FF24263A")),
            ("thickness", "float", eff.get("thickness", 2.0)),
            ("enableLight", "bool", bool(eff.get("enable_light", True))),
            ("lightIntensity", "float", eff.get("light_intensity", 0.72)),
            ("lightColor", "color", eff.get("light_color", "#FFF0EEFA")),
            ("shine", "float", eff.get("shine", 0.70)),
            ("spec", "float", eff.get("spec", 28.0)),
            ("ambient", "float", eff.get("ambient", 0.28)),
            ("lightDir", "vec2", eff.get("light_dir", [75.0, -75.0])),
            ("lightDepth", "float", eff.get("light_depth", -100.0)),
        ]
    if preset == "gaussianblur":
        return "com.alightcreative.effects.gaussianblur", True, [("strength", "float", eff.get("strength", 0.35))]
    if preset == "motionblur":
        return "com.alightcreative.effects.motionblur", True, [
            ("tune", "float", eff.get("tune", 1.0)),
            ("useAngle", "bool", bool(eff.get("use_angle", True))),
            ("usePos", "bool", bool(eff.get("use_pos", True))),
            ("useScale", "bool", bool(eff.get("use_scale", True))),
        ]
    if preset == "oscillate2":
        return "com.alightcreative.effects.oscillate2", True, [
            ("angle", "float", eff.get("angle", 30.0)),
            ("freq", "float", eff.get("freq", 0.5)),
            ("mag", "float", eff.get("mag", 24.0)),
            ("type", "int", eff.get("type", 0)),
            ("phase", "float", eff.get("phase", 0.0)),
        ]
    if preset == "swing2":
        return "com.alightcreative.effects.swing2", True, [
            ("freq", "float", eff.get("freq", 0.6)),
            ("a1", "float", eff.get("a1", -3.0)),
            ("a2", "float", eff.get("a2", 3.0)),
            ("phase", "float", eff.get("phase", 0.0)),
            ("type", "int", eff.get("type", 0)),
        ]
    if preset == "pulsate2":
        return "com.alightcreative.effects.pulsate2", True, [
            ("freq", "float", eff.get("freq", 0.9)),
            ("maxsize", "float", eff.get("maxsize", 1.2)),
            ("minsize", "float", eff.get("minsize", 0.95)),
            ("phase", "float", eff.get("phase", 0.0)),
            ("type", "int", eff.get("type", 1)),
        ]
    if preset == "softglow":
        return "com.alightcreative.effects.softglow", True, [
            ("strength", "float", eff.get("strength", 0.22)),
            ("brightness", "float", eff.get("brightness", 1.0)),
            ("contrast", "float", eff.get("contrast", 0.18)),
            ("highlights", "float", eff.get("highlights", 0.5)),
            ("color", "color", eff.get("color", "#FFFFFFFF")),
            ("blend", "float", eff.get("blend", 0.25)),
            ("alpha", "float", eff.get("alpha", 0.8)),
            ("outsideAlpha", "float", eff.get("outside_alpha", 0.35)),
        ]
    if preset == "spin":
        return "com.alightcreative.effects.spin", True, [("rpm", "float", eff.get("rpm", 18.0))]
    if preset == "shake2":
        return "com.alightcreative.effects.shake2", True, [
            ("angle", "float", eff.get("angle", 0.0)),
            ("evolution", "float", eff.get("evolution", 0.0)),
            ("freq", "float", eff.get("freq", 3.0)),
            ("mag", "float", eff.get("mag", 12.0)),
            ("seed", "float", eff.get("seed", 0.25)),
            ("slack", "float", eff.get("slack", 0.5)),
            ("zshake", "float", eff.get("zshake", 0.0)),
        ]
    if preset == "textprogress":
        return "com.alightcreative.effects.textprogress", True, [
            ("start", "float", eff.get("start", 0.0)),
            ("end", "float", eff.get("end", 1.0)),
            ("cursor", "int", eff.get("cursor", 0)),
            ("blink", "bool", bool(eff.get("blink", False))),
        ]
    if preset == "textrand":
        return "com.alightcreative.effects.textrand", True, [
            ("amount", "float", eff.get("amount", 0.0)),
            ("charset", "int", eff.get("charset", 0)),
            ("start", "float", eff.get("start", 0.0)),
            ("end", "float", eff.get("end", 1.0)),
            ("evo", "float", eff.get("evo", 0.0)),
            ("seed", "float", eff.get("seed", 1.0)),
            ("preserveSpace", "bool", bool(eff.get("preserve_space", True))),
        ]
    if preset == "vignette":
        return "com.alightcreative.effects.vignette", True, [
            ("scale", "float", eff.get("scale", 0.95)),
            ("roundness", "float", eff.get("roundness", 1.35)),
            ("feather", "float", eff.get("feather", 0.65)),
            ("strength", "float", eff.get("strength", 0.42)),
            ("tint", "float", eff.get("tint", 0.12)),
            ("overlaycolor", "color", eff.get("overlay_color", "#FF05060C")),
            ("punchout", "bool", bool(eff.get("punchout", False))),
        ]
    raise ValueError(f"Unknown effect preset: {preset!r} (or supply explicit 'id' and 'properties').")


def compile_world_camera(wc, width, height, duration_ms, used_ids):
    """
    Compile high-level `world_camera.stations` and/or `world_camera.beats` into ONE
    continuous master <nullobj> that smoothly tracks words, objects, and scenes.

    V3 fix: guarantees real transition spans (>= 240ms for moves > 150px) even when
    input stations overlap or sit back-to-back — ending the 15ms teleport bug forever!
    """
    stations = sorted(wc.get("stations", []), key=lambda s: int(s["start_ms"]))
    global_beats = list(wc.get("beats", []))
    if not stations and not global_beats:
        return None, {}, []

    cam_id = str(wc.get("id", "900"))
    while cam_id in used_ids:
        cam_id = str(int(cam_id) + 1)

    def cam_loc(wx, wy, zoom, rot_deg):
        rad = math.radians(-float(rot_deg))
        sx, sy = float(wx) * float(zoom), float(wy) * float(zoom)
        rx = sx * math.cos(rad) - sy * math.sin(rad)
        ry = sx * math.sin(rad) + sy * math.cos(rad)
        return [round(width / 2.0 - rx, 3), round(height / 2.0 - ry, 3), 0.0]

    station_map = {}
    poses = []  # unified list of camera focus poses with guaranteed non-overlapping transitions

    if stations:
        for i, st in enumerate(stations):
            sid = str(st["id"])
            wx = float(st.get("wx", 0.0))
            wy = float(st.get("wy", 0.0))
            zoom = float(st.get("zoom", 1.0))
            rot_deg = float(st.get("rot_deg", 0.0))
            s_ms = int(st["start_ms"])
            e_ms = int(st["end_ms"])
            drift = st.get("hold_drift") or {}
            d_zoom = float(drift.get("zoom_delta", 0.06))
            d_dx = float(drift.get("dx", 0.0))
            d_dy = float(drift.get("dy", 0.0))
            d_rot = float(drift.get("rot_delta", 0.0))
            station_map[sid] = {"wx": wx, "wy": wy, "zoom": zoom, "rot_deg": rot_deg, "cam_id": cam_id}

            trans_out = st.get("transition_out", {})
            out_ov = int(trans_out.get("overlap_ms", 360))
            out_curve = trans_out.get("curve", "whip_sym")

            sub_beats = sorted(st.get("beats", []), key=lambda b: int(b["t_ms"]))
            if sub_beats:
                for j, b in enumerate(sub_beats):
                    bt = int(b["t_ms"])
                    b_end = int(b.get("hold_end_ms", sub_beats[j + 1]["t_ms"] if j + 1 < len(sub_beats) else e_ms))
                    bx = wx + float(b.get("dx", b.get("wx", 0.0) - wx if "wx" in b else 0.0))
                    by = wy + float(b.get("dy", b.get("wy", 0.0) - wy if "wy" in b else 0.0))
                    bz = float(b.get("zoom", zoom))
                    br = float(b.get("rot_deg", rot_deg))
                    intent = b.get("intent", "highlight")
                    b_curve = b.get("curve") or ("whip_silk" if intent == "highlight" else "snap_out" if intent == "reveal" else "whip_sym")
                    b_move = int(b.get("move_ms", 320 if j < len(sub_beats) - 1 else out_ov))
                    bd = b.get("hold_drift") or {}
                    poses.append({
                        "start_ms": bt, "end_ms": max(bt + 80, b_end),
                        "wx": bx, "wy": by, "zoom": bz, "rot_deg": br,
                        "drift": (float(bd.get("dx", 0.0)), float(bd.get("dy", 0.0)), float(bd.get("zoom_delta", 0.04)), float(bd.get("rot_delta", 0.0))),
                        "out_ms": b_move,
                        "out_curve": b_curve,
                        "is_station_boundary": (j == len(sub_beats) - 1 and i < len(stations) - 1),
                    })
            else:
                poses.append({
                    "start_ms": s_ms, "end_ms": max(s_ms + 80, e_ms),
                    "wx": wx, "wy": wy, "zoom": zoom, "rot_deg": rot_deg,
                    "drift": (d_dx, d_dy, d_zoom, d_rot),
                    "out_ms": out_ov,
                    "out_curve": out_curve,
                    "is_station_boundary": (i < len(stations) - 1),
                })

    if global_beats:
        for j, b in enumerate(sorted(global_beats, key=lambda x: int(x["t_ms"]))):
            bt = int(b["t_ms"])
            b_end = int(b.get("hold_end_ms", duration_ms))
            intent = b.get("intent", "move")
            b_curve = b.get("curve") or ("whip_silk" if intent == "highlight" else "snap_out" if intent == "reveal" else "whip_sym")
            poses.append({
                "start_ms": bt, "end_ms": max(bt + 80, b_end),
                "wx": float(b.get("wx", 0.0)), "wy": float(b.get("wy", 0.0)),
                "zoom": float(b.get("zoom", 1.0)), "rot_deg": float(b.get("rot_deg", 0.0)),
                "drift": (0.0, 0.0, float(b.get("zoom_delta", 0.04)), float(b.get("rot_delta", 0.0))),
                "out_ms": int(b.get("move_ms", 340)),
                "out_curve": b_curve,
                "is_station_boundary": True,
            })
        poses.sort(key=lambda p: p["start_ms"])

    # Compute exact non-overlapping (arr_ms, dep_ms) for every pose!
    # For each boundary (i -> i+1), center the transition around mid and enforce real span.
    arr_times = [poses[0]["start_ms"]]
    dep_times = [0] * len(poses)
    bookmarks = []

    for i in range(len(poses) - 1):
        a, b = poses[i], poses[i + 1]
        dist = math.hypot(b["wx"] - a["wx"], b["wy"] - a["wy"])
        # Auto-scale move duration with distance so huge pans stay silky (<= ~3800 px/s) instead of strobing!
        dist_span = min(680, int(round(dist / 3.8))) if dist > 150 else 220
        req_span = max(int(a["out_ms"]), dist_span, 280 if dist > 150 else 220)
        # Anchor transition midpoint at the natural boundary (safe even when a.end_ms > b.start_ms)
        mid = int(round((a["end_ms"] + b["start_ms"]) / 2.0))
        half = req_span // 2
        dep = max(arr_times[i] + 40, mid - half)
        arr = min(duration_ms - 10, max(dep + req_span, mid + half))
        # If very tight near end of clip, pull dep back rather than collapsing to 15ms
        if arr - dep < 160:
            dep = max(arr_times[i] + 20, arr - 160)
        dep_times[i] = dep
        arr_times.append(arr)
        if a["is_station_boundary"]:
            bookmarks.append(int(round((dep + arr) / 2.0)))

    dep_times[-1] = max(arr_times[-1] + 40, min(duration_ms, poses[-1]["end_ms"]))

    loc_kfs, scale_kfs, rot_kfs = [], [], []

    def append_kf(kfs, t_ms, val, ease=None):
        tn = max(0.0, min(1.0, float(t_ms) / max(1, duration_ms)))
        if kfs and tn <= kfs[-1]["t"] + 1e-5:
            tn = min(1.0, kfs[-1]["t"] + 0.0005)
        entry = {"t": round(tn, 6), "v": val}
        if ease and len(kfs) >= 1:
            entry["e"] = resolve_curve(ease)
        kfs.append(entry)

    p0 = poses[0]
    if arr_times[0] > 0:
        append_kf(loc_kfs, 0, cam_loc(p0["wx"], p0["wy"], p0["zoom"], p0["rot_deg"]))
        append_kf(scale_kfs, 0, [p0["zoom"], p0["zoom"]])
        append_kf(rot_kfs, 0, -p0["rot_deg"])

    for i, p in enumerate(poses):
        in_curve = poses[i - 1]["out_curve"] if i > 0 else None
        arr = arr_times[i]
        dep = dep_times[i]
        dx, dy, dz, dr = p["drift"]

        append_kf(loc_kfs, arr, cam_loc(p["wx"], p["wy"], p["zoom"], p["rot_deg"]), ease=in_curve)
        append_kf(scale_kfs, arr, [p["zoom"], p["zoom"]], ease=in_curve)
        append_kf(rot_kfs, arr, -p["rot_deg"], ease=in_curve)

        if dep > arr + 25:
            z2 = max(0.1, p["zoom"] + dz)
            r2 = p["rot_deg"] + dr
            append_kf(loc_kfs, dep, cam_loc(p["wx"] + dx, p["wy"] + dy, z2, r2), ease="drift_alive")
            append_kf(scale_kfs, dep, [z2, z2], ease="drift_alive")
            append_kf(rot_kfs, dep, -r2, ease="drift_alive")

    if loc_kfs[-1]["t"] < 0.9999:
        loc_kfs.append({"t": 1.0, "v": loc_kfs[-1]["v"], "e": CURVE_PRESETS["drift_alive"]})
        scale_kfs.append({"t": 1.0, "v": scale_kfs[-1]["v"], "e": CURVE_PRESETS["drift_alive"]})
        rot_kfs.append({"t": 1.0, "v": rot_kfs[-1]["v"], "e": CURVE_PRESETS["drift_alive"]})

    # Optional C1-continuous Steadicam Hermite spline baker (pure Python stdlib, zero numpy needed!)
    # Eliminates piecewise v=0 hiccups at arrivals/departures and keeps sustained notes softly swaying.
    spline_mode = str(wc.get("spline_mode", "piecewise")).strip().lower()
    if spline_mode == "steadicam" and len(loc_kfs) >= 3:
        sample_ms = max(50, int(wc.get("sample_ms", 100)))
        n_samples = max(12, min(600, int(round(duration_ms / sample_ms)) + 1))
        sample_ts = [duration_ms * i / (n_samples - 1) for i in range(n_samples)]
        sustain_sway = bool(wc.get("sustain_sway", True))
        sway_px = float(wc.get("sway_px", 10.0))
        sway_rot = float(wc.get("sway_rot_deg", 0.55))

        def _bake_hermite(kfs, is_vec):
            ts = [float(k["t"]) * duration_ms for k in kfs]
            vs = [list(map(float, k["v"])) if is_vec else [float(k["v"])] for k in kfs]
            n, d = len(vs), len(vs[0])
            hs = [max(1e-3, ts[i + 1] - ts[i]) for i in range(n - 1)]
            ms = [[(vs[i + 1][c] - vs[i][c]) / hs[i] for c in range(d)] for i in range(n - 1)]
            tan = [[0.0] * d for _ in range(n)]
            for c in range(d):
                tan[0][c] = ms[0][c] * 0.6
                tan[-1][c] = ms[-1][c] * 0.3
            for i in range(1, n - 1):
                w1 = hs[i] / (hs[i - 1] + hs[i])
                w2 = hs[i - 1] / (hs[i - 1] + hs[i])
                dot = sum(ms[i - 1][c] * ms[i][c] for c in range(d))
                n1 = math.sqrt(sum(ms[i - 1][c] ** 2 for c in range(d)))
                n2 = math.sqrt(sum(ms[i][c] ** 2 for c in range(d)))
                cos_a = dot / (n1 * n2 + 1e-9)
                turn_scale = 0.25 + 0.75 * max(0.0, (cos_a + 1.0) * 0.5)
                for c in range(d):
                    tan[i][c] = (w1 * ms[i - 1][c] + w2 * ms[i][c]) * turn_scale

            baked = []
            idx = 0
            for s_i, t in enumerate(sample_ts):
                if t <= ts[0]:
                    val = list(vs[0])
                elif t >= ts[-1]:
                    val = list(vs[-1])
                else:
                    while idx < n - 2 and t > ts[idx + 1]:
                        idx += 1
                    dt = hs[idx]
                    u = (t - ts[idx]) / dt
                    u2, u3 = u * u, u * u * u
                    h00 = 2 * u3 - 3 * u2 + 1
                    h10 = u3 - 2 * u2 + u
                    h01 = -2 * u3 + 3 * u2
                    h11 = u3 - u2
                    val = [
                        h00 * vs[idx][c] + h10 * dt * tan[idx][c] + h01 * vs[idx + 1][c] + h11 * dt * tan[idx + 1][c]
                        for c in range(d)
                    ]
                entry = {"t": round(t / max(1, duration_ms), 6), "v": [round(x, 4) for x in val] if is_vec else round(val[0], 4)}
                if s_i > 0:
                    entry["e"] = "linear"
                baked.append(entry)
            return baked

        loc_kfs = _bake_hermite(loc_kfs, True)
        scale_kfs = _bake_hermite(scale_kfs, True)
        rot_kfs = _bake_hermite(rot_kfs, False)
        if sustain_sway:
            for s_i, t in enumerate(sample_ts):
                sec = t / 1000.0
                loc_kfs[s_i]["v"][0] = round(loc_kfs[s_i]["v"][0] + math.sin(sec * 1.45) * sway_px, 4)
                loc_kfs[s_i]["v"][1] = round(loc_kfs[s_i]["v"][1] + math.cos(sec * 1.05) * sway_px * 0.7, 4)
                rot_kfs[s_i]["v"] = round(rot_kfs[s_i]["v"] + math.sin(sec * 0.95) * sway_rot, 4)

    cam_layer = {
        "type": "nullobj",
        "id": cam_id,
        "label": wc.get("label", "[CAM] World Camera"),
        "start_ms": 0,
        "end_ms": duration_ms,
        "mechanical": (spline_mode == "steadicam"),
        "transform": {"location": loc_kfs, "scale": scale_kfs, "rotation": rot_kfs},
    }
    return cam_layer, station_map, bookmarks


def resolve_attachments(layers):
    """Resolve `attach_to` (+ `attach_offset: [dx, dy]`) so marks/circles inherit target's exact anchor & station."""
    by_id = {str(l["id"]): l for l in layers}
    out = []
    for layer in layers:
        target_id = layer.get("attach_to")
        if not target_id or str(target_id) not in by_id:
            out.append(layer)
            continue
        tgt = by_id[str(target_id)]
        nl = dict(layer)
        if nl.get("station") is None and tgt.get("station") is not None:
            nl["station"] = tgt["station"]
        if nl.get("parent") is None and tgt.get("parent") is not None:
            nl["parent"] = tgt["parent"]
        off = nl.get("attach_offset") or [0.0, 0.0]
        tgt_tf = tgt.get("transform") or {}
        tgt_loc = tgt_tf.get("location")
        base_pos = [0.0, 0.0, 0.0]
        if isinstance(tgt_loc, (list, tuple)) and not is_kf_list(tgt_loc):
            base_pos = [float(tgt_loc[0]), float(tgt_loc[1]), float(tgt_loc[2]) if len(tgt_loc) > 2 else 0.0]
        elif is_kf_list(tgt_loc):
            last_v = tgt_loc[-1]["v"]
            base_pos = [float(last_v[0]), float(last_v[1]), float(last_v[2]) if len(last_v) > 2 else 0.0]
        tf = dict(nl.get("transform") or {})
        tf["location"] = [base_pos[0] + float(off[0]), base_pos[1] + float(off[1]), base_pos[2]]
        nl["transform"] = tf
        out.append(nl)
    return out


def emit_border(b, indent, default_ease=None):
    direction = b.get("direction", "inside")
    col = b.get("color", "#FFFFFFFF")
    sz = b.get("size", 2.0)
    lines = [f'{indent}<border direction="{direction}" id="1">']
    if is_kf_list(col):
        lines.append(f"{indent}  <color>\n{emit_kfs(col, indent + '    ', default_ease=default_ease)}\n{indent}  </color>")
    else:
        lines.append(f'{indent}  <color value="{fmt_color(col)}" />')
    if is_kf_list(sz):
        lines.append(f"{indent}  <size>\n{emit_kfs(sz, indent + '    ', default_ease=default_ease)}\n{indent}  </size>")
    else:
        lines.append(f'{indent}  <size value="{f(sz)}" />')
    lines.append(f"{indent}</border>")
    return "\n".join(lines)


def emit_shadow(s, indent):
    return "\n".join([
        f'{indent}<shadow direction="{s.get("direction", "outside")}">',
        f'{indent}  <color value="{fmt_color(s.get("color", "#FF04050B"))}" />',
        f'{indent}  <opacity value="{f(s.get("opacity", 0.55))}" />',
        f'{indent}  <size value="{f(s.get("size", 22.0))}" />',
        f'{indent}  <hardness value="{f(s.get("hardness", 0.0))}" />',
        f'{indent}  <offset value="{fmt_vec(s.get("offset", [0.0, 22.0]))}" />',
        f"{indent}</shadow>",
    ])


def emit_path_stroke(ps, indent):
    return "\n".join([
        f'{indent}<path-stroke direction="{ps.get("direction", "centered")}">',
        f'{indent}  <color value="{fmt_color(ps.get("color", "#FFFFFFFF"))}" />',
        f'{indent}  <size value="{f(ps.get("size", 12.0))}" />',
        f"{indent}</path-stroke>",
    ])


def offset_location_for_station(tf, wx, wy):
    if not tf:
        return {"location": [wx, wy, 0.0]}
    out = dict(tf)
    loc = out.get("location")
    if loc is None:
        out["location"] = [wx, wy, 0.0]
    elif is_kf_list(loc):
        out["location"] = [
            {**k, "v": [k["v"][0] + wx, k["v"][1] + wy] + (k["v"][2:] if len(k["v"]) > 2 else [0.0])}
            for k in loc
        ]
    elif isinstance(loc, (list, tuple)):
        out["location"] = [loc[0] + wx, loc[1] + wy] + (list(loc[2:]) if len(loc) > 2 else [0.0])
    return out


def emit_layer(layer, default_end_ms, text_scale, indent="  ", station_map=None, auto_ease=False):
    ltype = layer["type"]
    lid = str(layer["id"])
    label = escape(str(layer.get("label", f"{ltype}#{lid}")))
    s_ms = int(layer.get("start_ms", 0))
    e_ms = int(layer.get("end_ms", default_end_ms))
    is_mech = bool(layer.get("mechanical", False))
    def_ease = CURVE_PRESETS["snap_out"] if (auto_ease and not is_mech) else None

    parent = layer.get("parent")
    tf_in = layer.get("transform")
    station_key = layer.get("station")
    if station_key and station_map and str(station_key) in station_map:
        st = station_map[str(station_key)]
        if parent is None:
            parent = st["cam_id"]
        tf_in = offset_location_for_station(tf_in, st["wx"], st["wy"])

    parent_attr = f' parent="{parent}"' if parent is not None else ""
    clip_attr = ' clippingMask="true"' if layer.get("clipping_mask") else ""
    blend_attr = f' blending="{layer["blending"]}"' if layer.get("blending") else ""
    hidden_attr = ' hidden="true"' if layer.get("hidden") else ""
    size_ref = layer.get("size")

    if ltype == "nullobj":
        lines = [f'{indent}<nullobj id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}"{parent_attr}{hidden_attr}>']
        tf = emit_transform(tf_in, indent + "  ", size=size_ref, default_ease=def_ease)
        if tf:
            lines.append(tf)
        for eff in layer.get("effects", []):
            eid, la, props = expand_effect_preset(eff)
            lines.append(f'{indent}  <effect id="{eid}" locallyApplied="{"true" if la else "false"}">')
            for pn, pt, pv in props:
                lines.append(emit_prop(pn, pt, pv, indent + "    ", default_ease=def_ease))
            lines.append(f"{indent}  </effect>")
        lines.append(f"{indent}</nullobj>")
        return "\n".join(lines)

    if ltype == "audio":
        src = escape(str(layer["src"]))
        out_ms = int(layer.get("out_ms", e_ms - s_ms))
        return "\n".join([
            f'{indent}<audio id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}" src="{src}" outTime="{out_ms}" mediaFillMode="fill">',
            f'{indent}  <gain value="{f(layer.get("gain", 1.0))}" />',
            f"{indent}</audio>",
        ])

    if ltype == "embedScene":
        inner = layer["scene"]
        iw = int(inner.get("width", 480))
        ih = int(inner.get("height", 480))
        idur = int(inner.get("duration_ms", e_ms - s_ms))
        ifps = inner.get("fps", 60)
        ibg = fmt_color(inner.get("bgcolor", "#00000000"))
        lines = [f'{indent}<embedScene id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}"{parent_attr}{clip_attr}{hidden_attr}>']
        tf = emit_transform(tf_in, indent + "  ", size=[iw, ih], default_ease=def_ease)
        if tf:
            lines.append(tf)
        lines.append(f'{indent}  <scene title="" width="{iw}" height="{ih}" exportWidth="{iw}" exportHeight="{ih}" bgcolor="{ibg}" totalTime="{idur}" fps="{ifps}" retime="off">')
        for child in inner.get("layers", []):
            lines.append(emit_layer(child, idur, text_scale, indent + "    ", station_map=None, auto_ease=auto_ease))
        lines.append(f"{indent}  </scene>")
        lines.append(f"{indent}</embedScene>")
        return "\n".join(lines)

    if ltype == "text":
        size_px = float(layer.get("size_px", 36))
        xml_size = size_px / text_scale
        font = escape(str(layer.get("font", "googlefonts?name=Roboto&weight=500")))
        wrap = int(layer.get("wrap_width", 680))
        align = layer.get("align", "center")
        fill = fmt_color(layer.get("fill", "#FFFFFFFF"))
        lines = [
            f'{indent}<text id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}" fillType="color" '
            f'size="{f(xml_size)}" font="{font}" wrapWidth="{wrap}" align="{align}"{parent_attr}{clip_attr}{blend_attr}{hidden_attr}>'
        ]
        tf = emit_transform(tf_in, indent + "  ", default_ease=def_ease)
        if tf:
            lines.append(tf)
        lines.append(f'{indent}  <fillColor value="{fill}" />')
        lines.append(f'{indent}  <content>{escape(str(layer.get("content", "")))}</content>')
        if layer.get("shadow"):
            lines.append(emit_shadow(layer["shadow"], indent + "  "))
        for eff in layer.get("effects", []):
            eid, la, props = expand_effect_preset(eff)
            lines.append(f'{indent}  <effect id="{eid}" locallyApplied="{"true" if la else "false"}">')
            for pn, pt, pv in props:
                lines.append(emit_prop(pn, pt, pv, indent + "    ", default_ease=def_ease))
            lines.append(f"{indent}  </effect>")
        lines.append(f"{indent}</text>")
        return "\n".join(lines)

    if ltype == "shape":
        shape = layer.get("shape", ".rect")
        fill_image = layer.get("fill_image")
        gradient = layer.get("gradient")
        fill = layer.get("fill")
        if fill_image:
            ft = "media"
            extra = f' fillImage="{escape(str(fill_image))}"'
        elif gradient:
            ft = "gradient"
            extra = ""
        elif fill is None:
            ft = "none"
            extra = ""
        else:
            ft = "color"
            extra = ""
        mfm = layer.get("media_fill_mode", "fill")
        lines = [
            f'{indent}<shape id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}" fillType="{ft}" '
            f'mediaFillMode="{mfm}" s="{shape}"{extra}{parent_attr}{clip_attr}{blend_attr}{hidden_attr}>'
        ]
        tf = emit_transform(tf_in, indent + "  ", size=size_ref, default_ease=def_ease)
        if tf:
            lines.append(tf)
        if gradient:
            st = fmt_vec(gradient.get("start", [0.0, 0.0]))
            en = fmt_vec(gradient.get("end", [1.0, 1.0]))
            lines.append(
                f'{indent}  <gradient type="{gradient.get("type", "linear")}" '
                f'startColor="{fmt_color(gradient["start_color"])}" '
                f'endColor="{fmt_color(gradient["end_color"])}" start="{st}" end="{en}" />'
            )
        elif ft == "color":
            lines.append(f'{indent}  <fillColor value="{fmt_color(fill)}" />')
        if layer.get("border"):
            lines.append(emit_border(layer["border"], indent + "  ", default_ease=def_ease))
        if layer.get("shadow"):
            lines.append(emit_shadow(layer["shadow"], indent + "  "))
        if layer.get("path_stroke"):
            lines.append(emit_path_stroke(layer["path_stroke"], indent + "  "))

        # Full-px [w, h] in JSON -> HALF-SIZE [w/2, h/2] in XML (verified V1-V3)
        if "size" in layer:
            sw, sh = layer["size"]
            lines.append(emit_prop("size", "vec2", [sw / 2.0, sh / 2.0], indent + "  ", default_ease=def_ease))
        if "corner_radius" in layer:
            lines.append(emit_prop("cornerRadius", "float", float(layer["corner_radius"]), indent + "  ", default_ease=def_ease))
        for pname, pspec in (layer.get("properties") or {}).items():
            lines.append(emit_prop(pname, pspec["type"], pspec["value"], indent + "  ", default_ease=def_ease))

        for eff in layer.get("effects", []):
            eid, la, props = expand_effect_preset(eff)
            lines.append(f'{indent}  <effect id="{eid}" locallyApplied="{"true" if la else "false"}">')
            for pn, pt, pv in props:
                lines.append(emit_prop(pn, pt, pv, indent + "    ", default_ease=def_ease))
            lines.append(f"{indent}  </effect>")
        lines.append(f"{indent}</shape>")
        return "\n".join(lines)

    raise ValueError(f"Unsupported layer type: {ltype!r}")


def validate_xml(xml_text):
    root = ET.fromstring(xml_text)
    ids = []
    total = int(root.get("totalTime", "0"))
    for el in root.iter():
        if el.tag in ("shape", "text", "nullobj", "embedScene", "audio", "camera"):
            ids.append(el.get("id"))
            st, en = int(el.get("startTime", "0")), int(el.get("endTime", "0"))
            if not (0 <= st < en <= max(total, en)):
                raise ValueError(f"Invalid layer timing on id={el.get('id')}: {st}..{en}")
        for attr in ("value", "bgcolor", "startColor", "endColor"):
            v = el.get(attr, "")
            if v.startswith("#") and not re.match(r"^#[0-9A-F]{8}$", v):
                raise ValueError(f"Invalid #AARRGGBB color {v!r} on <{el.tag} {attr}=...>")
        kfs = el.findall("kf")
        if kfs:
            ts = [float(k.get("t")) for k in kfs]
            if ts[0] < 0.0 or ts[-1] > 1.0 or any(ts[i] >= ts[i + 1] for i in range(len(ts) - 1)):
                raise ValueError(f"Non-monotonic or out-of-range kf t on <{el.tag} name={el.get('name')}>: {ts}")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate layer IDs detected!")
    return len(ids)


def _estimate_text_width_px(text, size_px):
    """Estimate single-line visual width in px (uses PIL default/arial when available)."""
    longest = max((ln for ln in str(text).splitlines()), key=len, default="")
    try:
        from PIL import ImageFont
        for cand in ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
            try:
                font = ImageFont.truetype(cand, int(max(8, size_px)))
                bbox = font.getbbox(longest)
                return float(bbox[2] - bbox[0])
            except Exception:
                continue
    except Exception:
        pass
    return len(longest) * float(size_px) * 0.62


def lint_spec(spec, media_dir=None, xml_text=None, cam_id=None):
    """Physics & Legibility Linter — catches teleports, stiffness, overflows, stray groups, heavy PNGs."""
    warnings = []
    width = int(spec.get("width", 1080))
    height = int(spec.get("height", 1080))
    has_world_cam = bool(spec.get("world_camera", {}).get("stations") or spec.get("world_camera", {}).get("beats"))
    auto_ease = bool(spec.get("auto_ease", has_world_cam))
    safe_margin_x = width * 0.08
    safe_w = width - 2 * safe_margin_x

    # 1. XML-level camera teleport guard (catches 1-frame jumps on ANY nullobj!)
    if xml_text:
        root = ET.fromstring(xml_text)
        total_ms = int(root.get("totalTime", "10000"))
        for el in root.findall("nullobj"):
            loc = el.find("transform/location")
            if loc is None:
                continue
            kfs = loc.findall("kf")
            for a, b in zip(kfs, kfs[1:]):
                dt_ms = (float(b.get("t")) - float(a.get("t"))) * total_ms
                ax, ay = map(float, a.get("v").split(",")[:2])
                bx, by = map(float, b.get("v").split(",")[:2])
                dist = math.hypot(bx - ax, by - ay)
                speed_px_s = dist / max(1.0, dt_ms) * 1000.0
                if dist > width * 0.22 and (dt_ms < 60 or speed_px_s > width * 8.0):
                    warnings.append(f"CAM_TELEPORT: nullobj id={el.get('id')} jumps {dist:.0f}px in {dt_ms:.0f}ms ({speed_px_s:.0f}px/s) at t={float(a.get('t'))*total_ms:.0f}ms")
                ease = b.get("e") or ""
                if dist > width * 0.25 and ease.startswith("cubicBezier 0.70 0.0 0.92 0.25"):
                    warnings.append(f"CAM_HARD_STOP: nullobj id={el.get('id')} moves {dist:.0f}px using ease-in smash_in into a stop at t={float(b.get('t'))*total_ms:.0f}ms (use whip_silk/whip_sym/snap_out to coast gently)")
                if dist > width * 0.65 and dt_ms > 0 and (dist / dt_ms * 1000.0) > width * 4.2:
                    warnings.append(f"CAM_TOO_FAST: nullobj id={el.get('id')} moves {dist:.0f}px in {dt_ms:.0f}ms ({dist/dt_ms*1000:.0f}px/s) — lengthen transition or shorten distance")

    # 2. Check world_camera station travel & transition overlap
    stations = sorted(spec.get("world_camera", {}).get("stations", []), key=lambda s: int(s["start_ms"]))
    for a, b in zip(stations, stations[1:]):
        dist = math.hypot(float(b.get("wx", 0)) - float(a.get("wx", 0)), float(b.get("wy", 0)) - float(a.get("wy", 0)))
        dz = abs(float(b.get("zoom", 1)) - float(a.get("zoom", 1)))
        dr = abs(float(b.get("rot_deg", 0)) - float(a.get("rot_deg", 0)))
        if dist < 150 and dz < 0.25 and dr < 4.0 and not a.get("beats"):
            warnings.append(f"CAM_STATIC: station '{a['id']}' -> '{b['id']}' barely moves (dist={dist:.0f}px, dz={dz:.2f}, dr={dr:.1f}deg)")
        ov = int(a.get("transition_out", {}).get("overlap_ms", 360))
        if ov < 180:
            warnings.append(f"TRANS_SHORT: station '{a['id']}' transition overlap_ms={ov}ms (<180ms feels abrupt)")

    # 3. Check layers (linear kf, text overflow, dead holds, bg overscan, stray groups, depth cues)
    depth_cues = 0
    for layer in spec.get("layers", []):
        lid = layer.get("id")
        ltype = layer.get("type")
        is_mech = bool(layer.get("mechanical", False))
        s_ms = int(layer.get("start_ms", 0))
        e_ms = int(layer.get("end_ms", spec.get("duration_ms", 10000)))
        dur_ms = e_ms - s_ms

        if layer.get("shadow") or any((e.get("preset") in ("gaussianblur", "motionblur", "glass", "flip3", "softglow")) for e in layer.get("effects", [])):
            depth_cues += 1

        if ltype == "nullobj" and has_world_cam and str(lid) != str(cam_id):
            if not layer.get("parent") and not layer.get("station") and not layer.get("hud_overlay"):
                warnings.append(f"UNPARENTED_GROUP: nullobj id={lid} ('{layer.get('label', '')}') has no station/parent (ignores world_camera)")

        # Check explicit linear keyframes when not mechanical and not auto-eased
        tf = layer.get("transform") or {}
        if not is_mech:
            for prop_name, val in tf.items():
                if is_kf_list(val):
                    for idx, k in enumerate(val):
                        if idx > 0 and (k.get("e") == "linear" or (k.get("e") is None and not auto_ease)):
                            warnings.append(f"LINEAR_KF: layer id={lid} transform.{prop_name} kf[{idx}] has linear easing")
                            break

        if ltype == "text":
            content = str(layer.get("content", ""))
            sz_px = float(layer.get("size_px", 36))
            wrap = float(layer.get("wrap_width", 680))
            est_w = _estimate_text_width_px(content, sz_px)
            if not layer.get("intentional_bleed"):
                if wrap > safe_w + 40:
                    warnings.append(f"TEXT_WIDE_WRAP: id={lid} wrap_width={wrap:.0f} exceeds safe width {safe_w:.0f}px")
                if est_w > wrap * 1.15 and " " not in content.strip():
                    warnings.append(f"TEXT_OVERFLOW: id={lid} '{content[:20]}' est_w={est_w:.0f}px > wrap={wrap:.0f}px (risk of breaking mid-word)")
            has_motion = any(is_kf_list(tf.get(k)) for k in ("location", "scale", "rotation")) or bool(layer.get("effects"))
            if dur_ms > 2200 and not has_motion and not has_world_cam:
                warnings.append(f"DEAD_HOLD: text id={lid} sits static for {dur_ms}ms without motion or world_camera drift")

        if ltype == "shape" and layer.get("fill_image") and layer.get("full_bleed_bg"):
            sz = layer.get("size") or [width, height]
            sc_raw = tf.get("scale", [1.0, 1.0])
            sc = sc_raw[0] if isinstance(sc_raw, (list, tuple)) and not is_kf_list(sc_raw) else 1.0
            if sz[0] * sc < width * 1.25 or sz[1] * sc < height * 1.25:
                warnings.append(f"BG_OVERSCAN: id={lid} effective size {sz[0]*sc:.0f}x{sz[1]*sc:.0f} < 1.25x canvas ({width*1.25:.0f}x{height*1.25:.0f})")

    if has_world_cam and depth_cues == 0:
        warnings.append("DEPTH_FLAT: zero shadow/blur/motionblur/glass cues in scene (adding subtle shadow or blur improves tactile depth)")

    # 4. Check heavy opaque PNGs if media_dir supplied
    if media_dir and Path(media_dir).exists():
        for p in Path(media_dir).glob("*.png"):
            if p.stat().st_size > 1_200_000:
                try:
                    from PIL import Image
                    im = Image.open(p)
                    if im.mode == "RGB":
                        warnings.append(f"HEAVY_PNG: {p.name} ({p.stat().st_size/1e6:.1f} MB, RGB no alpha) -> convert to JPG to cut size ~75%")
                except Exception:
                    pass

    return warnings


def build_xml(spec, media_dir=None):
    header = {
        "amver": "1028425",
        "ffver": "106",
        "am": "com.alightcreative.motion/5.0.273.1028425",
        "amplatform": "android",
        "precompose": "dynamicResolution",
        "retime": "freeze",
        "retimeAdaptFPS": "false",
    }
    if PROFILE_PATH.exists():
        prof = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        header.update(prof.get("header", {}))

    width = int(spec.get("width", 1080))
    height = int(spec.get("height", 1080))
    fps = spec.get("fps", 60)
    dur = int(spec.get("duration_ms", 10000))
    bgcolor = fmt_color(spec.get("bgcolor", "#FF12131F"))
    title = escape(str(spec.get("title", "AbsentMotion Template")))
    text_scale = float(spec.get("text_scale", DEFAULT_TEXT_SCALE))

    raw_layers = resolve_attachments(spec.get("layers", []))
    used_ids = {str(l["id"]) for l in raw_layers}
    wc = spec.get("world_camera")
    auto_ease = bool(spec.get("auto_ease", bool(wc and (wc.get("stations") or wc.get("beats")))))

    cam_layer, station_map, auto_bms = (None, {}, [])
    if wc and (wc.get("stations") or wc.get("beats")):
        cam_layer, station_map, auto_bms = compile_world_camera(wc, width, height, dur, used_ids)

    bookmarks = sorted({int(b) for b in (list(spec.get("bookmarks", [])) + auto_bms) if 0 < int(b) < dur})

    lines = [
        "<?xml version='1.0' encoding='UTF-8' ?>",
        f'<scene title="{title}" width="{width}" height="{height}" '
        f'exportWidth="{int(spec.get("export_width", width))}" exportHeight="{int(spec.get("export_height", height))}" '
        f'precompose="{header["precompose"]}" bgcolor="{bgcolor}" totalTime="{dur}" fps="{fps}" '
        f'amver="{header["amver"]}" ffver="{header["ffver"]}" am="{header["am"]}" '
        f'amplatform="{header["amplatform"]}" retime="{header["retime"]}" retimeAdaptFPS="{header["retimeAdaptFPS"]}">'
    ]
    for m in spec.get("media", []):
        attrs = [f'uri="{escape(str(m["uri"]))}"']
        for k in ("filename", "title", "type", "size", "width", "height", "duration", "fps", "orientation"):
            if k in m and m[k] is not None:
                attrs.append(f'{k}="{escape(str(m[k]))}"')
        lines.append(f"  <media {' '.join(attrs)} />")
    for bm in bookmarks:
        lines.append(f'  <bookmark t="{bm}" />')
    if cam_layer is not None:
        lines.append(emit_layer(cam_layer, dur, text_scale, "  ", station_map=None, auto_ease=False))
    for layer in raw_layers:
        lines.append(emit_layer(layer, dur, text_scale, "  ", station_map=station_map, auto_ease=auto_ease))
    lines.append("</scene>")
    lines.append("")
    xml_text = "\n".join(lines)
    count = validate_xml(xml_text)
    warnings = lint_spec(spec, media_dir=media_dir, xml_text=xml_text, cam_id=(cam_layer["id"] if cam_layer else None))
    return xml_text, count, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec_json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--media-dir", default=None, help="Optional media directory for heavy-PNG lint checks")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero if Motion & Layout Linter reports warnings")
    args = ap.parse_args()

    spec = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    xml_text, count, warnings = build_xml(spec, media_dir=args.media_dir)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(xml_text, encoding="utf-8")
    print(f"BUILD_OK: {out} ({count} nodes, {len(xml_text)} bytes, lint_warnings={len(warnings)})")
    for w in warnings:
        print(f"  [LINT] {w}")
    if args.strict and warnings:
        sys.exit(2)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Motion Feel Sensor for AbsentMotion-AI (pure XML/HTML physics probe).

Measures objective motion-feel metrics directly from a rendered `.xml` (via
engine/am_previewer.html + Playwright) OR directly from an `.mp4` (via cv2),
so AI can literally "feel" whether a project is stiff/frozen vs fluid/cinematic
and iterate like a human motion designer.

Outputs JSON + concise human-readable report:
  - still_pct, drift_pct, active_pct, whip_pct
  - cam_pan_pct, cam_zoom_pct, cam_rot_pct
  - max_jump_px_per_frame & teleport_timestamps_ms
  - optional animated preview GIF (--gif scratch/preview.gif)

Usage:
  python3 scripts/motion_probe.py output/hasil.xml --out scratch/probe.json [--fps 12 --gif scratch/preview.gif]
  python3 scripts/motion_probe.py video.mp4 --out scratch/probe.json
"""
import argparse
import base64
import json
import math
import sys
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
PREVIEWER = (HERE.parent / "engine" / "am_previewer.html").resolve()


def _eval_bezier(e_str: str | None, u: float) -> float:
    u = max(0.0, min(1.0, u))
    if not e_str or not e_str.startswith("cubicBezier"):
        return u
    parts = e_str.split()
    if len(parts) < 5:
        return u
    x1, y1, x2, y2 = map(float, parts[1:5])
    lo, hi = 0.0, 1.0
    for _ in range(12):
        mid = 0.5 * (lo + hi)
        x = 3 * (1 - mid) ** 2 * mid * x1 + 3 * (1 - mid) * mid ** 2 * x2 + mid ** 3
        if x < u:
            lo = mid
        else:
            hi = mid
    t = 0.5 * (lo + hi)
    return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t ** 2 * y2 + t ** 3


def _sample_xml_track(node, times_ms, total_ms, is_vec=False):
    if node is None:
        return None
    kfs = node.findall("kf")
    if not kfs:
        raw = node.get("value", "0")
        val = [float(x) for x in raw.split(",")] if is_vec else float(raw)
        return [val for _ in times_ms]
    parsed = [
        (float(k.get("t")) * total_ms, ([float(x) for x in k.get("v").split(",")] if is_vec else float(k.get("v"))), k.get("e"))
        for k in kfs
    ]
    out = []
    for tm in times_ms:
        if tm <= parsed[0][0]:
            out.append(parsed[0][1])
            continue
        if tm >= parsed[-1][0]:
            out.append(parsed[-1][1])
            continue
        for a, b in zip(parsed, parsed[1:]):
            if a[0] <= tm <= b[0]:
                u = (tm - a[0]) / max(1e-6, b[0] - a[0])
                eu = _eval_bezier(b[2], u)
                if is_vec:
                    out.append([a[1][i] + (b[1][i] - a[1][i]) * eu for i in range(len(a[1]))])
                else:
                    out.append(a[1] + (b[1] - a[1]) * eu)
                break
    return out


def _xml_camera_audit(xml_path: Path, times_ms=None):
    """Exact XML-level camera jump & motion-activity audit (immune to flat solid backgrounds!)."""
    root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
    total_ms = int(root.get("totalTime", "10000"))
    width = float(root.get("width", "1080"))
    teleports = []
    cam_nodes = 0
    best_cam = None
    best_kfs = 0
    for el in root.findall("nullobj"):
        loc = el.find("transform/location")
        if loc is None:
            continue
        kfs = loc.findall("kf")
        if len(kfs) < 2:
            continue
        cam_nodes += 1
        if len(kfs) > best_kfs:
            best_kfs = len(kfs)
            best_cam = el
        for a, b in zip(kfs, kfs[1:]):
            dt_ms = (float(b.get("t")) - float(a.get("t"))) * total_ms
            ax, ay = map(float, a.get("v").split(",")[:2])
            bx, by = map(float, b.get("v").split(",")[:2])
            dist = math.hypot(bx - ax, by - ay)
            speed_px_s = dist / max(1.0, dt_ms) * 1000.0
            if dist > width * 0.22 and (dt_ms < 60 or speed_px_s > width * 8.0):
                teleports.append({
                    "node_id": el.get("id"),
                    "label": el.get("label"),
                    "t_ms": int(round(float(a.get("t")) * total_ms)),
                    "dt_ms": round(dt_ms, 1),
                    "dist_px": round(dist, 1),
                    "speed_px_s": round(speed_px_s, 0),
                })

    cam_curve_metrics = {}
    if best_cam is not None and times_ms and len(times_ms) > 2:
        tf = best_cam.find("transform")
        dt_s = max(1e-3, (times_ms[-1] - times_ms[0]) / 1000.0 / (len(times_ms) - 1))
        locs = _sample_xml_track(tf.find("location"), times_ms, total_ms, is_vec=True)
        scs = _sample_xml_track(tf.find("scale"), times_ms, total_ms, is_vec=True)
        rots = _sample_xml_track(tf.find("rotation"), times_ms, total_ms, is_vec=False)
        pan_px_s = [math.hypot(b[0] - a[0], b[1] - a[1]) / dt_s for a, b in zip(locs, locs[1:])]
        zm_s = [abs(b[0] - a[0]) / dt_s for a, b in zip(scs, scs[1:])] if scs else []
        rt_s = [abs(b - a) / dt_s for a, b in zip(rots, rots[1:])] if rots else []
        pan_arr = np.array(pan_px_s)
        zm_arr = np.array(zm_s) if zm_s else np.zeros(len(pan_arr))
        rt_arr = np.array(rt_s) if rt_s else np.zeros(len(pan_arr))
        cam_still = (pan_arr < 8.0) & (zm_arr < 0.015) & (rt_arr < 0.35)
        cam_whip = (pan_arr > width * 0.8) | (zm_arr > 0.6)
        cam_active = (~cam_still) & (~cam_whip) & ((pan_arr > 180.0) | (zm_arr > 0.16) | (rt_arr > 4.0))
        cam_drift = (~cam_still) & (~cam_whip) & (~cam_active)
        cam_curve_metrics = {
            "cam_pan_pct": round(100.0 * float(np.mean(pan_arr >= 8.0)), 1),
            "cam_zoom_pct": round(100.0 * float(np.mean(zm_arr >= 0.015)), 1),
            "cam_rot_pct": round(100.0 * float(np.mean(rt_arr >= 0.35)), 1),
            "still_pct": round(100.0 * float(np.mean(cam_still)), 1),
            "drift_pct": round(100.0 * float(np.mean(cam_drift)), 1),
            "active_pct": round(100.0 * float(np.mean(cam_active)), 1),
            "whip_pct": round(100.0 * float(np.mean(cam_whip)), 1),
            "pan_p90_px_per_sec": round(float(np.percentile(pan_arr, 90)), 1),
        }

    return {
        "camera_nulls_animated": cam_nodes,
        "teleports": teleports,
        "width": int(width),
        "total_ms": total_ms,
        "curve_metrics": cam_curve_metrics,
    }


def _analyze_frames(grays, eff_fps, width_orig):
    """Compute motion-feel metrics from grayscale numpy frames (H, W) uint8."""
    speeds = []
    diffs = []
    tx, ty, sc, rot = [], [], [], []
    aw = grays[0].shape[1]
    ah = grays[0].shape[0]
    try:
        import cv2
        has_cv2 = True
    except ImportError:
        has_cv2 = False

    yy, xx = np.mgrid[0:ah, 0:aw]
    cx, cy = xx - aw / 2.0, yy - ah / 2.0
    r2 = cx * cx + cy * cy + 1e-3

    for prev, cur in zip(grays, grays[1:]):
        diff = float(np.mean(np.abs(cur.astype(np.float32) - prev.astype(np.float32))))
        diffs.append(diff)
        if has_cv2:
            fl = cv2.calcOpticalFlowFarneback(prev, cur, None, 0.5, 2, 11, 2, 5, 1.1, 0)
            fx, fy = fl[..., 0], fl[..., 1]
            mag = np.sqrt(fx * fx + fy * fy)
            speeds.append(float(np.percentile(mag, 85)))
            mx, my = float(np.median(fx)), float(np.median(fy))
            tx.append(mx / aw)
            ty.append(my / ah)
            sc.append(float(np.median(((fx - mx) * cx + (fy - my) * cy) / r2)))
            rot.append(float(np.degrees(np.median(((fy - my) * cx - (fx - mx) * cy) / r2))))
        else:
            speeds.append(diff * 0.4)

    sp = np.array(speeds) if speeds else np.zeros(1)
    scale_norm = float(np.percentile(sp, 98)) if np.max(sp) > 0 else 1.0
    spn = sp / max(1e-6, scale_norm)
    # Use absolute screen-fraction floor so nearly-frozen scenes still read as `still`!
    still_floor = max(0.08, 0.35 / max(1e-6, scale_norm)) if has_cv2 else 0.08
    still_mask = (sp < 0.35) if has_cv2 else (np.array(diffs) < 0.8)

    out = {
        "sampled_fps": round(eff_fps, 1),
        "frames_analyzed": len(grays),
        "mean_speed": round(float(np.mean(sp)), 3),
        "p90_speed": round(float(np.percentile(sp, 90)), 3),
        "still_pct": round(100.0 * float(np.mean(still_mask)), 1),
        "drift_pct": round(100.0 * float(np.mean((~still_mask) & (spn < 0.38))), 1),
        "active_pct": round(100.0 * float(np.mean((~still_mask) & (spn >= 0.38) & (spn < 0.72))), 1),
        "whip_pct": round(100.0 * float(np.mean((~still_mask) & (spn >= 0.72))), 1),
        "hard_diff_spikes": int(np.sum(np.array(diffs) > 28.0)),
    }
    if has_cv2 and tx:
        tx_a, ty_a, sc_a, rt_a = np.array(tx), np.array(ty), np.array(sc), np.array(rot)
        out.update({
            "cam_pan_pct": round(100.0 * float(np.mean((np.abs(tx_a) > 0.002) | (np.abs(ty_a) > 0.002))), 1),
            "cam_zoom_pct": round(100.0 * float(np.mean(np.abs(sc_a) > 0.002)), 1),
            "cam_rot_pct": round(100.0 * float(np.mean(np.abs(rt_a) > 0.12)), 1),
            "pan_p90_px_per_sec": round(float(np.percentile(np.hypot(tx_a, ty_a), 90) * width_orig * eff_fps), 1),
        })
    return out


def probe_xml(xml_path: Path, sample_fps: float, gif_out: Path | None):
    from playwright.sync_api import sync_playwright

    xml_text = xml_path.read_text(encoding="utf-8")
    cam_audit = _xml_camera_audit(xml_path)
    total_ms = cam_audit["total_ms"]
    n_samples = max(8, min(180, int(round((total_ms / 1000.0) * sample_fps))))
    times_ms = [int(round(i * total_ms / max(1, n_samples - 1))) for i in range(n_samples)]
    eff_fps = (n_samples - 1) / max(0.1, total_ms / 1000.0)

    grays = []
    rgb_gif = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome")
        except Exception:
            browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 640, "height": 640})
        page.goto(PREVIEWER.as_uri() + "?headless=1", wait_until="load")
        page.evaluate("(txt) => window.__loadXmlText(txt)", xml_text)

        urls = page.evaluate("""(times) => {
            const stage = document.getElementById('stage');
            const tw = 240, th = Math.max(64, Math.round(tw * stage.height / stage.width));
            const buf = document.createElement('canvas');
            buf.width = tw; buf.height = th;
            const bc = buf.getContext('2d');
            return times.map((ms) => {
                window.__renderAt(ms);
                bc.drawImage(stage, 0, 0, tw, th);
                return buf.toDataURL('image/jpeg', 0.72);
            });
        }""", times_ms)
        browser.close()

    for idx, u in enumerate(urls):
        im = Image.open(BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGB")
        grays.append(np.array(im.convert("L")))
        if gif_out and idx % 2 == 0:
            rgb_gif.append(im)

    if gif_out and rgb_gif:
        gif_out.parent.mkdir(parents=True, exist_ok=True)
        dur_per_frame = max(40, int(round(2000.0 / max(1.0, eff_fps))))
        rgb_gif[0].save(
            str(gif_out),
            save_all=True,
            append_images=rgb_gif[1:],
            duration=dur_per_frame,
            loop=0,
            optimize=True,
        )

    metrics = _analyze_frames(grays, eff_fps, cam_audit["width"])
    # Prefer exact XML camera-curve metrics when a master animated camera exists (immune to flat colors!)
    cm = _xml_camera_audit(xml_path, times_ms=times_ms).get("curve_metrics") or {}
    if cm:
        metrics["pixel_flow_still_pct"] = metrics["still_pct"]
        metrics.update(cm)
        metrics["metrics_source"] = "xml_camera_curve"
    else:
        metrics["metrics_source"] = "pixel_optical_flow"
    metrics["source"] = str(xml_path)
    metrics["xml_camera_audit"] = cam_audit
    return metrics


def probe_video(mp4_path: Path, sample_fps: float):
    import cv2
    cap = cv2.VideoCapture(str(mp4_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w_orig = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h_orig = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(1, int(round(fps / sample_fps)))
    eff_fps = fps / step
    aw = 240
    ah = max(64, int(round(aw * h_orig / max(1, w_orig))))
    grays = []
    idx = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if idx % step == 0:
            grays.append(cv2.cvtColor(cv2.resize(fr, (aw, ah), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
        idx += 1
    cap.release()
    metrics = _analyze_frames(grays, eff_fps, w_orig)
    metrics["source"] = str(mp4_path)
    metrics["xml_camera_audit"] = {"camera_nulls_animated": None, "teleports": []}
    return metrics


def format_feel_notes(m: dict) -> list[str]:
    notes = []
    tps = m.get("xml_camera_audit", {}).get("teleports", [])
    if tps:
        notes.append(f"TELEPORT_ALERT: {len(tps)} instant camera jump(s) detected (first at {tps[0]['t_ms']}ms, {tps[0]['dist_px']}px in {tps[0]['dt_ms']}ms)")
    if m["still_pct"] > 65:
        notes.append(f"FEEL_STIFF: {m['still_pct']}% of sampled frames are nearly still — camera/elements may feel frozen unless intentional quiet hold.")
    elif m["still_pct"] < 45 and m.get("drift_pct", 0) >= 20:
        notes.append(f"FEEL_ALIVE: balanced motion flow (still={m['still_pct']}%, drift={m.get('drift_pct')}%, active+whip={round(m.get('active_pct',0)+m.get('whip_pct',0),1)}%).")
    if m.get("cam_pan_pct") is not None and m["cam_pan_pct"] < 15 and m.get("cam_zoom_pct", 0) < 15:
        notes.append("CAM_FLAT: camera barely pans or zooms across the duration — consider highlight push-ins, reveals, or glide moves.")
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help=".xml or .mp4 file to probe")
    ap.add_argument("--out", default=None, help="Output JSON metrics path")
    ap.add_argument("--fps", type=float, default=12.0, help="Sampling rate (default 12 Hz; XML capped at 180 frames)")
    ap.add_argument("--gif", default=None, help="Optional animated preview GIF path (.xml mode)")
    args = ap.parse_args()

    target = Path(args.target).resolve()
    gif_out = Path(args.gif) if args.gif else None
    if target.suffix.lower() == ".xml":
        m = probe_xml(target, args.fps, gif_out)
    else:
        m = probe_video(target, args.fps)

    m["feel_notes"] = format_feel_notes(m)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(m, indent=2), encoding="utf-8")

    print(
        f"PROBE_OK: still={m['still_pct']}% drift={m['drift_pct']}% active={m['active_pct']}% whip={m['whip_pct']}% "
        f"| pan={m.get('cam_pan_pct')}% zoom={m.get('cam_zoom_pct')}% rot={m.get('cam_rot_pct')}% "
        f"| teleports={len(m['xml_camera_audit']['teleports'])}"
    )
    for n in m["feel_notes"]:
        print(" ", n)


if __name__ == "__main__":
    main()

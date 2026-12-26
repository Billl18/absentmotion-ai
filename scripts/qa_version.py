#!/usr/bin/env python3
"""
Creative Version Snapshots, Visual Compare, & Revert Tool for AbsentMotion-AI.

Enables real human-like creative iteration:
  snapshot  -> save current scene.json + xml + qa_sheet + probe.json under scratch/versions/<tag>/
  list      -> show all saved versions with one-line motion-feel summaries
  compare   -> build side-by-side PNG comparing two versions + print metric deltas
  revert    -> restore a previous version's scene.json (& xml if requested) when an experiment felt worse

Usage:
  python3 scripts/qa_version.py snapshot v1 --scene scratch/scene.json --xml output/hasil.xml --qa scratch/qa_sheet.png --probe scratch/probe.json
  python3 scripts/qa_version.py list
  python3 scripts/qa_version.py compare v1 v2 --out scratch/compare_v1_v2.png
  python3 scripts/qa_version.py revert v1 --to-scene scratch/scene.json [--to-xml output/hasil.xml]
"""
import argparse
import json
import shutil
from pathlib import Path
from PIL import Image, ImageDraw

VERSIONS_DIR = Path("scratch/versions")


def _load_meta(vdir: Path) -> dict:
    p = vdir / "probe.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def cmd_snapshot(args):
    root = Path(args.dir) / args.tag
    root.mkdir(parents=True, exist_ok=True)
    for src, dst_name in (
        (args.scene, "scene.json"),
        (args.xml, "project.xml"),
        (args.qa, "qa_sheet.png"),
        (args.transitions, "qa_transitions.png"),
        (args.probe, "probe.json"),
    ):
        if src and Path(src).exists():
            shutil.copy2(src, root / dst_name)
    note_p = root / "note.txt"
    note_p.write_text(args.note or "", encoding="utf-8")
    print(f"SNAP_OK: {root} | note={args.note!r}")


def cmd_list(args):
    base = Path(args.dir)
    if not base.exists():
        print("NO_VERSIONS")
        return
    dirs = sorted(d for d in base.iterdir() if d.is_dir())
    if not dirs:
        print("NO_VERSIONS")
        return
    for d in dirs:
        m = _load_meta(d)
        note = (d / "note.txt").read_text(encoding="utf-8").strip() if (d / "note.txt").exists() else ""
        if m:
            tp = len(m.get("xml_camera_audit", {}).get("teleports", []))
            print(f"  {d.name:8} | still={m.get('still_pct')}% drift={m.get('drift_pct')}% pan={m.get('cam_pan_pct')}% tp={tp} | {note}")
        else:
            print(f"  {d.name:8} | (no probe) | {note}")


def cmd_compare(args):
    base = Path(args.dir)
    da, db = base / args.a, base / args.b
    ma, mb = _load_meta(da), _load_meta(db)
    print(f"COMPARE: {args.a} -> {args.b}")
    for key in ("still_pct", "drift_pct", "active_pct", "whip_pct", "cam_pan_pct", "cam_zoom_pct", "cam_rot_pct"):
        va, vb = ma.get(key), mb.get(key)
        if va is not None and vb is not None:
            print(f"  {key:14}: {va:>5} -> {vb:>5} (delta={vb - va:+.1f})")
    ta = len(ma.get("xml_camera_audit", {}).get("teleports", []))
    tb = len(mb.get("xml_camera_audit", {}).get("teleports", []))
    print(f"  {'teleports':14}: {ta:>5} -> {tb:>5} (delta={tb - ta:+d})")

    qa_a, qa_b = da / "qa_sheet.png", db / "qa_sheet.png"
    if qa_a.exists() and qa_b.exists():
        ia, ib = Image.open(qa_a).convert("RGB"), Image.open(qa_b).convert("RGB")
        h = max(ia.height, ib.height)
        ia = ia.resize((int(ia.width * h / ia.height), h)) if ia.height != h else ia
        ib = ib.resize((int(ib.width * h / ib.height), h)) if ib.height != h else ib
        pad, hdr = 16, 36
        canvas = Image.new("RGB", (ia.width + ib.width + pad * 3, h + hdr + pad), (15, 23, 42))
        draw = ImageDraw.Draw(canvas)
        draw.text((pad, 10), f"{args.a}  (still={ma.get('still_pct')}%, pan={ma.get('cam_pan_pct')}%)", fill=(226, 232, 240))
        draw.text((ia.width + pad * 2, 10), f"{args.b}  (still={mb.get('still_pct')}%, pan={mb.get('cam_pan_pct')}%)", fill=(56, 189, 248))
        canvas.paste(ia, (pad, hdr))
        canvas.paste(ib, (ia.width + pad * 2, hdr))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out)
        print(f"COMPARE_PNG_OK: {out}")


def cmd_revert(args):
    src_dir = Path(args.dir) / args.tag
    s_src = src_dir / "scene.json"
    if not s_src.exists():
        raise FileNotFoundError(f"Missing snapshot scene.json in {src_dir}")
    shutil.copy2(s_src, args.to_scene)
    msg = f"REVERT_OK: {args.tag} -> {args.to_scene}"
    if args.to_xml and (src_dir / "project.xml").exists():
        shutil.copy2(src_dir / "project.xml", args.to_xml)
        msg += f" & {args.to_xml}"
    print(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(VERSIONS_DIR))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_sn = sub.add_parser("snapshot")
    p_sn.add_argument("tag")
    p_sn.add_argument("--scene", required=True)
    p_sn.add_argument("--xml", default=None)
    p_sn.add_argument("--qa", default=None)
    p_sn.add_argument("--transitions", default=None)
    p_sn.add_argument("--probe", default=None)
    p_sn.add_argument("--note", default="")
    p_sn.set_defaults(func=cmd_snapshot)

    p_ls = sub.add_parser("list")
    p_ls.set_defaults(func=cmd_list)

    p_cp = sub.add_parser("compare")
    p_cp.add_argument("a")
    p_cp.add_argument("b")
    p_cp.add_argument("--out", default="scratch/compare.png")
    p_cp.set_defaults(func=cmd_compare)

    p_rv = sub.add_parser("revert")
    p_rv.add_argument("tag")
    p_rv.add_argument("--to-scene", required=True)
    p_rv.add_argument("--to-xml", default=None)
    p_rv.set_defaults(func=cmd_revert)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

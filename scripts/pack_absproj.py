#!/usr/bin/env python3
"""
Packager & Media-Swapper for AbsentMotion .absproj packages.
Matches AbsentMotion shared/kotlin/app/absentmotion/export/Exporter.kt:
  - Uncompressed ZIP (ZIP_STORED)
  - project.xml (media URIs rewritten to amproj:media/<n>_<safeName>)
  - media/<n>_<safeName>
  - manifest.json ({"format": "absentmotion-package", "version": 1, ...})

Usage:
  Pack XML + media files (opens in Projects tab by default):
    python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media
  Pack XML + media files as an auto-import Template (opens in Templates -> Use Template):
    python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media --as-template
  Swap photo/audio inside an existing .absproj without opening the editor:
    python3 scripts/pack_absproj.py --swap template.absproj --replace 1=new_photo.jpg --out output/custom.absproj
"""
import argparse
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name).strip("_") or "asset"


def collect_media_uris(root):
    uris = []
    seen = set()
    for el in root.iter():
        for attr in ("uri", "fillImage", "fillVideo", "src"):
            v = el.get(attr)
            if v and v not in seen:
                seen.add(v)
                uris.append(v)
    return uris


def rewrite_uris(xml_text, mapping):
    out = xml_text
    for old, new in mapping.items():
        out = out.replace(f'"{old}"', f'"{new}"')
    return out


def pack(xml_path, out_path, media_dir=None, as_template=False):
    xml_text = Path(xml_path).read_text(encoding="utf-8")
    root = ET.fromstring(xml_text)
    title = root.get("title", Path(xml_path).stem)
    uris = collect_media_uris(root)
    base_dir = Path(media_dir) if media_dir else Path(xml_path).parent

    mapping = {}
    media_records = []
    files_to_pack = []

    for idx, uri in enumerate(uris, start=1):
        fname = Path(uri.split(":", 1)[-1]).name
        sname = safe_name(fname)
        entry = f"media/{idx}_{sname}"
        new_uri = f"amproj:{entry}"
        mapping[uri] = new_uri

        candidate = base_dir / fname
        if not candidate.exists():
            alt = base_dir / uri.split(":", 1)[-1]
            candidate = alt if alt.exists() else None

        rec = {"uri": new_uri, "file": fname}
        if candidate is not None:
            rec["entry"] = entry
            files_to_pack.append((entry, candidate.read_bytes()))
        else:
            print(f"[warn] media file not found locally for uri={uri!r} (slot kept empty)")
        media_records.append(rec)

    portable_xml = rewrite_uris(xml_text, mapping)
    manifest = {
        "version": 1,
        "title": title,
        "project": "project.xml",
        "media": media_records,
        "fonts": [],
    }
    # Verified in AbsentMotion Importer.kt & ImporterTest.kt:
    #   "format": "absentmotion-package" -> imports into Projects tab
    #   omitting "format"                  -> auto-imports into Templates tab (Use Template)
    if not as_template:
        manifest = {"format": "absentmotion-package", **manifest}

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("project.xml", portable_xml.encode("utf-8"))
        for entry, raw in files_to_pack:
            zf.writestr(entry, raw)
        zf.writestr("manifest.json", json.dumps(manifest, indent=1).encode("utf-8"))
    mode = "template" if as_template else "project"
    print(f"ABSPROJ_OK: {out} (mode={mode}, {len(files_to_pack)}/{len(uris)} media packed, {out.stat().st_size} bytes)")


def swap(absproj_in, out_path, replacements, as_template=False):
    rep_map = {}
    for item in replacements:
        key, fpath = item.split("=", 1)
        rep_map[key.strip()] = Path(fpath.strip())

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(absproj_in, "r") as zin:
        manifest = json.loads(zin.read("manifest.json").decode("utf-8"))
        xml_text = zin.read(manifest.get("project", "project.xml")).decode("utf-8")
        entries = {name: zin.read(name) for name in zin.namelist()}

    replaced = 0
    for idx, rec in enumerate(manifest.get("media", []), start=1):
        target_key = None
        if str(idx) in rep_map:
            target_key = str(idx)
        elif rec.get("file") in rep_map:
            target_key = rec["file"]
        if not target_key:
            continue
        src_file = rep_map[target_key]
        if not src_file.exists():
            raise FileNotFoundError(f"Replacement file not found: {src_file}")
        old_entry = rec.get("entry")
        if old_entry and old_entry in entries:
            entries[old_entry] = src_file.read_bytes()
        else:
            new_entry = f"media/{idx}_{safe_name(src_file.name)}"
            new_uri = f"amproj:{new_entry}"
            xml_text = xml_text.replace(f'"{rec["uri"]}"', f'"{new_uri}"')
            rec["uri"] = new_uri
            rec["file"] = src_file.name
            rec["entry"] = new_entry
            entries[new_entry] = src_file.read_bytes()
        replaced += 1

    if as_template:
        manifest.pop("format", None)
    entries[manifest.get("project", "project.xml")] = xml_text.encode("utf-8")
    entries["manifest.json"] = json.dumps(manifest, indent=1).encode("utf-8")

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)
    mode = "template" if "format" not in manifest or manifest.get("format") != "absentmotion-package" else "project"
    print(f"SWAP_OK: {out} (mode={mode}, {replaced} media replaced, {out.stat().st_size} bytes)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?")
    ap.add_argument("--swap", default=None, help="Existing .absproj to replace media inside")
    ap.add_argument("--replace", action="append", default=[], help="index_or_filename=path/to/new_file")
    ap.add_argument("--media-dir", default=None)
    ap.add_argument("--as-template", action="store_true", help="Omit format='absentmotion-package' so AbsentMotion auto-imports into Templates -> Use Template")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    if args.swap:
        swap(args.swap, args.out, args.replace, as_template=args.as_template)
    elif args.input:
        pack(args.input, args.out, args.media_dir, as_template=args.as_template)
    else:
        ap.error("Provide <input.xml> or --swap <input.absproj>")


if __name__ == "__main__":
    main()

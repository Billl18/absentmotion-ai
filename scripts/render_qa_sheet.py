#!/usr/bin/env python3
"""
Headless QA contact-sheet generator for AbsentMotion/Alight Motion .xml
using engine/am_previewer.html so AI can visually inspect frames before delivery.

Usage:
    python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png [--cols 4 --rows 3]
"""
import argparse
import base64
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PREVIEWER = (HERE.parent / "engine" / "am_previewer.html").resolve()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml_path")
    ap.add_argument("out_png", nargs="?", default=None)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=3)
    args = ap.parse_args()

    xml_path = Path(args.xml_path).resolve()
    xml_text = xml_path.read_text(encoding="utf-8")
    out_png = Path(args.out_png) if args.out_png else xml_path.with_name(xml_path.stem + "_qa_sheet.png")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    errors = []

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome")
        except Exception:
            browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
        page.on("console", lambda m: errors.append(f"CONSOLE_{m.type}: {m.text}") if m.type == "error" else None)

        page.goto(PREVIEWER.as_uri() + "?headless=1", wait_until="load")
        page.evaluate("(txt) => window.__loadXmlText(txt)", xml_text)

        data_url = page.evaluate("""({cols, rows}) => {
            const count = cols * rows;
            const total = window.__getDurationMs();
            const stage = document.getElementById('stage');
            const tw = 360, th = Math.round(tw * stage.height / stage.width);
            const sheet = document.createElement('canvas');
            sheet.width = tw * cols;
            sheet.height = (th + 24) * rows;
            const sc = sheet.getContext('2d');
            sc.fillStyle = '#0f172a';
            sc.fillRect(0, 0, sheet.width, sheet.height);
            for (let i = 0; i < count; i++) {
                const ms = (i / Math.max(1, count - 1)) * total;
                window.__renderAt(ms);
                const cx = (i % cols) * tw, cy = Math.floor(i / cols) * (th + 24);
                sc.drawImage(stage, cx, cy, tw, th);
                sc.fillStyle = '#e2e8f0';
                sc.font = 'bold 13px monospace';
                sc.fillText(`t = ${(ms / 1000).toFixed(2)}s`, cx + 8, cy + th + 16);
            }
            return sheet.toDataURL('image/png');
        }""", {"cols": args.cols, "rows": args.rows})
        browser.close()

    out_png.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
    print(f"QA_SHEET_OK: {out_png} | ERRORS={len(errors)}")
    for e in errors:
        print(" ", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

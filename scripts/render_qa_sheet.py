#!/usr/bin/env python3
"""
Headless QA contact-sheet & transition-strip generator for AbsentMotion/Alight Motion .xml
using engine/am_previewer.html so AI can visually inspect BOTH layout AND transition smoothness.

Usage:
    python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png \
        [--cols 4 --rows 4] [--transitions scratch/qa_transitions.png --step-ms 70]
"""
import argparse
import base64
import sys
import xml.etree.ElementTree as ET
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
    ap.add_argument("--transitions", default=None, help="Optional output PNG showing 5-frame strips around each <bookmark> transition")
    ap.add_argument("--step-ms", type=int, default=70, help="Frame spacing inside transition strips (default 70ms)")
    ap.add_argument("--max-transitions", type=int, default=6)
    args = ap.parse_args()

    xml_path = Path(args.xml_path).resolve()
    xml_text = xml_path.read_text(encoding="utf-8")
    root = ET.fromstring(xml_text)
    total_ms = int(root.get("totalTime", "10000"))
    bookmarks = [int(b.get("t")) for b in root.findall("bookmark") if 0 < int(b.get("t")) < total_ms]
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
        out_png.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))

        trans_msg = ""
        if args.transitions:
            bms = bookmarks[:args.max_transitions]
            if not bms:
                # Sample evenly if no bookmarks were set
                bms = [int(total_ms * k / 4) for k in (1, 2, 3)]
            trans_url = page.evaluate("""({bms, stepMs}) => {
                const total = window.__getDurationMs();
                const stage = document.getElementById('stage');
                const cols = 5, rows = bms.length;
                const tw = 240, th = Math.round(tw * stage.height / stage.width);
                const sheet = document.createElement('canvas');
                sheet.width = tw * cols;
                sheet.height = (th + 26) * rows;
                const sc = sheet.getContext('2d');
                sc.fillStyle = '#0f172a';
                sc.fillRect(0, 0, sheet.width, sheet.height);
                const offsets = [-2 * stepMs, -stepMs, 0, stepMs, 2 * stepMs];
                for (let r = 0; r < rows; r++) {
                    const center = bms[r];
                    for (let c = 0; c < cols; c++) {
                        const ms = Math.max(0, Math.min(total, center + offsets[c]));
                        window.__renderAt(ms);
                        const cx = c * tw, cy = r * (th + 26);
                        sc.drawImage(stage, cx, cy, tw, th);
                        sc.fillStyle = c === 2 ? '#38bdf8' : '#e2e8f0';
                        sc.font = 'bold 11px monospace';
                        sc.fillText(`T${r+1} ${(ms / 1000).toFixed(2)}s`, cx + 6, cy + th + 17);
                    }
                }
                return sheet.toDataURL('image/png');
            }""", {"bms": bms, "stepMs": args.step_ms})
            trans_path = Path(args.transitions)
            trans_path.parent.mkdir(parents=True, exist_ok=True)
            trans_path.write_bytes(base64.b64decode(trans_url.split(",", 1)[1]))
            trans_msg = f" | TRANSITIONS={trans_path} ({len(bms)} strips x 5f @ {args.step_ms}ms)"

        browser.close()

    print(f"QA_SHEET_OK: {out_png}{trans_msg} | ERRORS={len(errors)}")
    for e in errors:
        print(" ", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

# AbsentMotion AI Engine — Universal Workspace Guide

Repository ini adalah **Mesin Pembuat Motion Graphics `.xml` & `.absproj`** (kompatibel **AbsentMotion** & **Alight Motion**) beserta **Visual QA Previewer (`engine/am_previewer.html`)**, **Motion Feel Sensor (`scripts/motion_probe.py`)**, dan **Version Compare/Revert (`scripts/qa_version.py`)**.

> **Prinsip Pure Machine:** Repo ini netral & terbuka — bebas aturan tema, daftar larangan klise, atau batasan gaya. Arahan kreatif user dan `concept_spec.json` selalu menjadi prioritas tertinggi.

---

## 1. Setup & Perintah Utama
```bash
bash scripts/setup.sh
```
Hindari perintah hapus destruktif (`rm -rf`). Simpan file kerja di `scratch/` dan hasil akhir di `output/`.

1. **Rhythm Audio (bila belum ada `audio_map.json`):**
   ```bash
   python3 scripts/analyze_audio_lite.py scratch/lagu.mp3 --out scratch/audio_map.json
   ```
2. **Build `.xml` + Physics/Legibility Linter:**
   ```bash
   python3 scripts/am_builder.py scratch/scene.json --out output/template.xml --media-dir scratch/media
   ```
   - Mendukung `world_camera.stations` **dan** `world_camera.beats` (tracking fokus per kata/objek: `highlight` / `reveal` / `move` / `drift`), kurva (`snap_out`, `whip_sym`, `smash_in`, `drift_alive`, `overshoot_soft`), serta `attach_to` agar elemen aksen otomatis mengunci koordinat targetnya.
   - Tambahkan `--strict` untuk memaksa nol warning (`CAM_TELEPORT`, `CAM_STATIC`, `TRANS_SHORT`, `LINEAR_KF`, `UNPARENTED_GROUP`, `TEXT_OVERFLOW`, `TEXT_WIDE_WRAP`, `BG_OVERSCAN`, `DEAD_HOLD`, `HEAVY_PNG`, `DEPTH_FLAT`).
3. **Dual Visual QA + Motion Feel Sensor:**
   ```bash
   python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png --cols 4 --rows 4 --transitions scratch/qa_transitions.png --step-ms 70
   python3 scripts/motion_probe.py output/template.xml --out scratch/probe.json --gif scratch/preview.gif
   ```
   - Periksa `qa_sheet.png` (komposisi, keterbacaan, depth), `qa_transitions.png` (kehalusan perpindahan), dan `probe.json` (`still_pct`, `drift_pct`, `cam_pan_pct`, `teleports`).
4. **Loop Iterasi Kreatif (`Snapshot → Compare → Keep/Revert`):**
   ```bash
   python3 scripts/qa_version.py snapshot v1 --scene scratch/scene.json --xml output/template.xml --qa scratch/qa_sheet.png --transitions scratch/qa_transitions.png --probe scratch/probe.json --note "draft pertama"
   python3 scripts/qa_version.py compare v1 v2 --out scratch/compare_v1_v2.png
   python3 scripts/qa_version.py revert v1 --to-scene scratch/scene.json --to-xml output/template.xml
   ```
5. **Bungkus Paket `.absproj` (format ZIP tanpa kompresi):**
   - Masuk tab **`Projects`**:
     ```bash
     python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media
     ```
   - Masuk tab **`Templates → Use Template`** *(menghapus `"format": "absentmotion-package"` dari `manifest.json`; catatan: di AbsentMotion bawaan semua layer `fillType="media"` ikut muncul sebagai slot media — gunakan shape/gradient/vector native bila elemen tersebut tidak boleh diganti user)*:
     ```bash
     python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media --as-template
     ```
   - Swap media tanpa membuka editor:
     ```bash
     python3 scripts/pack_absproj.py --swap input.absproj --replace 1=foto_baru.jpg --out output/hasil.absproj
     ```

## 2. Konvensi Kalibrasi Utama (`calibration_profile.json`)
- `size` di JSON ditulis pixel penuh (`w, h`) → otomatis dibagi `2` (`HALF-SIZE`).
- `text.size_px` ditulis pixel visual (`1080px` base) → otomatis dibagi `2.3`.
- Warna `#RRGGBB` / `#AARRGGBB` → otomatis dinormalkan ke `#AARRGGBB` huruf besar.
- Keyframe `t` dalam `[0.0..1.0]` per window layer.
- Di dalam `<embedScene>`, selalu tulis `transform.location` eksplisit dengan pusat `[iw/2, ih/2, 0]`.
- `pivot` di AbsentMotion asli menggeser origin draw sebesar `-pivot` (kompensasikan di `location`; `am_previewer.html` belum memvisualisasikan offset `pivot`).

## 3. Skill Teknis Opsional (`Skill/`)
- **`Skill/lyric_video_music/SKILL.md`** — Khusus **Lyric Video Music** mengalir: `world_camera.spline_mode: "steadicam"` (C¹ Hermite kontinu tanpa berhenti `v=0`), `sustain_sway` untuk nada panjang, dan 1 latar dunia utuh.
- **`Skill/kinetic_director/SKILL.md`** — Cara berpikir motion designer manusia (*feeling*, `camera_beats`, asset prompt workflow, dan loop iterasi `snapshot/compare/revert`).
- **`Skill/template_lirik_foto/SKILL.md`** — Panduan opsional desain template lirik + foto bergaya kartu *Liquid Glass* & mode `--as-template`.

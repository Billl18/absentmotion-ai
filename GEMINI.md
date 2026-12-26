# AbsentMotion AI Engine — Universal Workspace Guide

Repository ini adalah **Mesin Pembuat Template Motion Graphics `.xml` & `.absproj`** (kompatibel **AbsentMotion** & **Alight Motion**) beserta **Visual QA Previewer Headless (`engine/am_previewer.html` + `scripts/render_qa_sheet.py`)** dan **Skill Opsional (`Skill/`)** yang bisa dijalankan di **Gemini Web App, VPS, CI, maupun PC lokal**.

> **Prinsip Fleksibilitas (`User Prompt Always Wins`)**:
> Repo ini murni **mesin universal** tanpa aturan folder Google Drive, jadwal otomatis, atau branding pribadi. Semua panduan di **`Skill/`** bersifat opsional dan selalu tunduk pada arahan prompt user.

---

## 1. Setup & Aturan Eksekusi Aman
1. Jalankan setup sekali di Linux/Gemini Web App:
   ```bash
   bash scripts/setup.sh
   ```
2. Hindari perintah hapus destruktif (`rm -rf`). Simpan file kerja sementara di `scratch/` dan hasil akhir di `output/`.
3. **Alur Kerja Standar (4 Langkah — AI Wajib "Melihat" QA Sheet!):**
   - Tulis spesifikasi adegan ke `scratch/scene.json` (bukan menebak `.xml` mentah).
   - Build `.xml` terkalibrasi + audit otomatis:
     ```bash
     python3 scripts/am_builder.py scratch/scene.json --out output/template.xml
     ```
   - Render contact sheet QA 4×3 lewat Chromium headless:
     ```bash
     python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png
     ```
   - **Buka & periksa `scratch/qa_sheet.png` secara visual:** cek posisi teks, overlap, margin aman, kontras, slot foto (`clippingMask`), dan alur timing. Bila ada yang kurang, revisi `scratch/scene.json` lalu ulangi build + QA sheet sampai rapi.
   - *(Opsional bila butuh paket siap pakai berisi foto placeholder/audio untuk AbsentMotion)*:
     ```bash
     python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media
     ```

## 2. Konvensi Kalibrasi Utama (`calibration_profile.json`)
- `am_builder.py` otomatis mengonversi satuan agar AI tidak salah hitung:
  - `size` di JSON ditulis dalam **pixel penuh** (`w`, `h`) → builder otomatis membagi `2` (`HALF-SIZE` di XML).
  - `text.size_px` di JSON ditulis dalam **pixel visual** (pada kanvas `1080`) → builder otomatis membagi `2.3` ke satuan font AM/AbsentMotion.
  - Warna boleh ditulis `#RRGGBB` atau `#AARRGGBB` → builder selalu menormalkan ke `#AARRGGBB` huruf besar (alpha di depan).
  - Keyframe `t` otomatis dipetakan ke `[0.0..1.0]` per window layer (`start_ms`..`end_ms`). Gunakan `exit_ms` agar layer bertumpuk dengan `start_ms` berbeda tetap keluar serempak.
- Pakai **`<gradient>` linear/radial native + orb `gaussianblur`** (hindari `fourcolorgradient` jika targetnya mencakup Alight Motion asli, karena memunculkan artefak sudut hitam di AM 5.x).
- **Slot Foto User-Friendly:** gunakan **2 layer terpisah** — shape mask di bawah + layer foto (`media`) dengan **`"clipping_mask": true`** di atas (bukan `fillType="media"` yang mengunci crop ke *Fill/Fit/Stretch*).

## 3. Swap Media di Paket `.absproj` Tanpa Membuka Editor
```bash
python3 scripts/pack_absproj.py --swap input.absproj --replace 1=foto_baru.jpg --out output/hasil.absproj
```

## 4. Skill Teknis Opsional (`Skill/`)
- **`Skill/template_lirik_foto/SKILL.md`** — Panduan opsional desain template lirik + foto bergaya kartu *Liquid Glass*, pemisahan `effect.glass` vs `flip3`, penamaan layer user-friendly, dan checklist QA visual.

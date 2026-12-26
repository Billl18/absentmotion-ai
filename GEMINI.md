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
   - *(Bila user mengirim lagu tanpa `audio_map` dari Stage 1)* ekstrak BPM/beat/onset cepat tanpa `librosa`:
     ```bash
     python3 scripts/analyze_audio_lite.py scratch/lagu.mp3 --out scratch/audio_map.json
     ```
   - Tulis spesifikasi adegan ke `scratch/scene.json` (bukan menebak `.xml` mentah). Gunakan blok **`world_camera.stations`** + `"station": "<id>"` + preset kurva (`snap_out`, `whip_sym`, `smash_in`, `drift_alive`, `overshoot_soft`) dan nama `pivot` (`top_left`, `bottom_center`, dll.) agar gerak kamera mulus melintasi kanvas besar tanpa *hard reset*.
   - Build `.xml` terkalibrasi + **Motion & Layout Linter** otomatis:
     ```bash
     python3 scripts/am_builder.py scratch/scene.json --out output/template.xml --media-dir scratch/media
     ```
     *(Tambahkan `--strict` untuk memaksa nol warning linter: `LINEAR_KF`, `TEXT_OVERFLOW`, `TEXT_WIDE_WRAP`, `BG_OVERSCAN`, `CAM_STATIC`, `TRANS_SHORT`, `DEAD_HOLD`, `HEAVY_PNG`.)*
   - Render contact sheet QA **beserta strip transisi rapat** (`5 frame × 70ms` per perpindahan stasiun) lewat Chromium headless:
     ```bash
     python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png --cols 4 --rows 4 --transitions scratch/qa_transitions.png --step-ms 70
     ```
   - **Buka & periksa `scratch/qa_sheet.png` DAN `scratch/qa_transitions.png` secara visual:** cek posisi teks, overlap, margin aman, kontras, tepi hitam saat kamera *pan/zoom-out*, kelancaran transisi, dan slot foto (`clippingMask`). Bila ada yang kurang, revisi `scratch/scene.json` lalu ulangi build + QA sampai rapi.
   - *(Opsional bila butuh paket siap pakai berisi media/audio untuk AbsentMotion)*:
     - **Masuk tab `Projects` (buka timeline editor):**
       ```bash
       python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media
       ```
     - **Masuk tab `Templates → Use Template` (user tinggal ganti media tanpa masuk editor — teruji langsung di AbsentMotion):**
       ```bash
       python3 scripts/pack_absproj.py output/template.xml --out output/template.absproj --media-dir scratch/media --as-template
       ```
       *(Flag `--as-template` menghapus `"format": "absentmotion-package"` dari `manifest.json` sesuai perilaku `Importer.kt` / `ImporterTest.kt`. Catatan: file `.absproj` memang berformat ZIP tanpa kompresi — bila browser/download mengubah ekstensinya menjadi `.zip`, cukup rename kembali ke `.absproj` tanpa di-extract.)*

## 2. Konvensi Kalibrasi Utama (`calibration_profile.json`)
- `am_builder.py` otomatis mengonversi satuan agar AI tidak salah hitung:
  - `size` di JSON ditulis dalam **pixel penuh** (`w`, `h`) → builder otomatis membagi `2` (`HALF-SIZE` di XML).
  - `text.size_px` di JSON ditulis dalam **pixel visual** (pada kanvas `1080`) → builder otomatis membagi `2.3` ke satuan font AM/AbsentMotion.
  - Warna boleh ditulis `#RRGGBB` atau `#AARRGGBB` → builder selalu menormalkan ke `#AARRGGBB` huruf besar (alpha di depan).
  - Keyframe `t` otomatis dipetakan ke `[0.0..1.0]` per window layer (`start_ms`..`end_ms`). Gunakan `exit_ms` agar layer bertumpuk dengan `start_ms` berbeda tetap keluar serempak.
- Pakai **`<gradient>` linear/radial native + orb `gaussianblur`** (hindari `fourcolorgradient` jika targetnya mencakup Alight Motion asli, karena memunculkan artefak sudut hitam di AM 5.x).
- **Slot Foto User-Friendly:** gunakan **2 layer terpisah** — shape mask di bawah + layer foto (`fillType="media"`) dengan **`"clipping_mask": true`** di atas. Slot ini tetap terbaca oleh layar `Use Template` sekaligus memudahkan user menggeser/zoom foto bila nanti membuka timeline editor.
- **Aturan Seleksi Slot di `Templates → Use Template` (`--as-template`):**
  - Layar `Use Template` AbsentMotion (`TemplateEditor.slotsOf`) otomatis menampilkan **semua** layer yang memakai `fillType="media"` (dikelompokkan per file/URI; layer `<audio>` tidak ikut jadi slot).
  - AbsentMotion bawaan belum memiliki atribut khusus untuk mengunci 1 layer gambar `fillType="media"`. Karena itu, **saat targetnya `--as-template`**, buat latar dekorasi, tekstur (dot-grid/grain/vignette), bingkai, ornamen, dan ikon statis memakai **shape / `<gradient>` / `<path-stroke>` / blur orbs native** — sisakan file PNG/media `fillType="media"` **hanya untuk slot yang memang boleh diganti user**. (Satu URI foto yang dipakai di beberapa layer otomatis digabung menjadi **1 slot**.)

## 3. Swap Media di Paket `.absproj` Tanpa Membuka Editor
```bash
python3 scripts/pack_absproj.py --swap input.absproj --replace 1=foto_baru.jpg --out output/hasil.absproj
```

## 4. Skill Teknis Opsional (`Skill/`)
- **`Skill/kinetic_director/SKILL.md`** — Panduan eksekusi Stage 2 berbasis `concept_spec.json`, `world_camera`, 4 kurva kecepatan resmi, aset *overscan*, `embedScene`, dan dual QA (`qa_sheet.png` + `qa_transitions.png`).
- **`Skill/template_lirik_foto/SKILL.md`** — Panduan opsional desain template lirik + foto bergaya kartu *Liquid Glass*, pemisahan `effect.glass` vs `flip3`, penamaan layer user-friendly, dan mode `--as-template`.

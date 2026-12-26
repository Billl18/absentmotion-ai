---
name: absentmotion-kinetic-director
description: Skill eksekusi Stage 2 untuk membangun proyek motion graphics AbsentMotion/Alight Motion berbasis world_camera, kurva graph-editor, overscan aset, embedScene, dan Motion QA dari file concept_spec.json (maupun brief bebas).
---

# Skill Opsional: Kinetic Director (Stage 2 Builder)

Gunakan skill ini saat membangun video lirik atau motion graphics dinamis (terutama saat menerima **`concept_spec.json`** dari tahap konseptor). Selalu patuhi arahan spesifik prompt user.

## 1. Memahami Kontrak `concept_spec.json`
Jika user melampirkan `concept_spec.json`:
- **Ikuti `world_concept` & `palette` & `typography`** secara setia — jangan mengganti metafora dunia atau mengarang lirik baru.
- **Kunci timing ke `audio_map.words[]`, `beats_ms[]`, dan `onsets_ms[]`**. Bila tidak ada `audio_map` dari user, jalankan `python3 scripts/analyze_audio_lite.py <lagu> --out scratch/audio_map.json`.
- **Terjemahkan `stations[]` langsung ke `world_camera.stations` di `scratch/scene.json`** (`wx`, `wy`, `zoom`, `rot_deg`, `hold_drift`, `transition_out`). Jangan membuat 6–8 `<nullobj>` kamera terpisah yang semuanya reset ke tengah kanvas!

## 2. Aturan Motion Smooth & Anti-Kaku
- **1 Kanvas Dunia Berkelanjutan (`world_camera`):** tiap layer stasiun cukup memakai `"station": "<id>"` dengan koordinat `location` lokal (pusat stasiun = `[0, 0, 0]`). Biarkan `am_builder.py` menghitung translasi, rotasi, skala, dan overlap transisi `280–450 ms`.
- **4 Kurva Resmi (`CURVE_PRESETS` — tanpa `linear` ekspresif):**
  - `"snap_out"` (`cubicBezier 0.08 0.92 0.18 1.0`, `160–280 ms`): elemen & teks masuk.
  - `"whip_sym"` (`cubicBezier 0.82 0.0 0.18 1.0`, `220–420 ms`): perpindahan stasiun kamera.
  - `"smash_in"` (`cubicBezier 0.70 0.0 0.92 0.25`, `140–260 ms`): *anticipation* masuk ke *drop*/portal.
  - `"drift_alive"` (`cubicBezier 0.37 0.0 0.63 1.0`): gerak napas halus selama teks dibaca.
  - *(Hanya pakai `"mechanical": true` bila memang butuh gerak mekanik konstan seperti jarum jam / putaran vinyl.)*
- **Pivot & Motion Blur:** gunakan nama pivot (`"top_left"`, `"bottom_center"`, dll.) **hanya bila perlu titik engsel khusus** dan ingat di AbsentMotion asli `<pivot>` menggeser origin draw sebesar `-pivot` (tambahkan nilai `pivot` ke `location` untuk menjaga posisi visual — `am_previewer.html` belum memvisualisasikan offset `pivot`). Pasang preset `motionblur` pada elemen utama yang bergerak cepat.
- **Visual Anchor & Reading Hierarchy:** setiap lirik utama menempel pada objek jangkar/permukaan (atau *negative space* ≥60%). Jaga kontras ukuran `1 Hero : 1 Support : 1 Micro` (rasio `1:4` s/d `1:6`), dan gunakan `intentional_bleed: true` hanya bila kata raksasa memang sengaja dipotong tepi poster.

## 3. Aset Ringan, Overscan, & Kompatibilitas Template
- **Overscan latar penuh:** beri `"full_bleed_bg": true` dan siapkan gambar latar **`1.3×–1.5×`** lebih besar dari ukuran kanvas (mis. `1440×2560` untuk `1080×1920`) supaya tepi hitam tidak pernah bocor saat kamera *pan/zoom-out/rotate*.
- **Format efisien:** background tanpa alpha → **JPEG/WebP** (`~150–400 KB`), PNG transparan hanya untuk *cutout*/overlay.
- **Timeline bersih:** bungkus kelompok huruf/ikon kompleks (mis. orbit teks atau badge multi-layer) ke dalam **`embedScene`**. *(Di dalam `embedScene` berukuran `iw × ih`, selalu tulis `transform.location` eksplisit dengan pusat `[iw/2, ih/2, 0]`, karena AbsentMotion asli menaruh layer tanpa `<location>` di sudut `(0,0)`.)*
- **Mode `--as-template` (`export_mode: "template"`):** buat tekstur/dekorasi statis (dot-grid, grain, ornamen, ikon) dengan **shape / `<gradient>` / `<path-stroke>` / blur orbs native** agar hanya slot foto user (`fillType="media"`) yang tampil di layar **`Use Template`**.

## 4. Build, Linter, & Dual Visual QA (Wajib!)
1. `python3 scripts/am_builder.py scratch/scene.json --out output/template.xml --media-dir scratch/media`
   *(Periksa setiap baris `[LINT]` dan perbaiki semua peringatan `LINEAR_KF`, `TEXT_OVERFLOW`, `BG_OVERSCAN`, `CAM_STATIC`, `TRANS_SHORT`, `DEAD_HOLD`, dan `HEAVY_PNG`.)*
2. `python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png --cols 4 --rows 4 --transitions scratch/qa_transitions.png --step-ms 70`
3. Buka & inspeksi **keduanya**:
   - `scratch/qa_sheet.png` — layout, margin aman, kontras teks, objek jangkar, dan alur kepadatan visual.
   - `scratch/qa_transitions.png` — kehalusan perpindahan stasiun, kontinuitas arah gerak, dan tidak ada tepi hitam bocor di tengah *whip*!
4. Revisi `scratch/scene.json` → build → QA ulang sampai bersih, lalu bungkus `.absproj` (tambahkan `--as-template` bila `export_mode: "template"`).

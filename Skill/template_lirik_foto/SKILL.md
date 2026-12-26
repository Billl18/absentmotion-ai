---
name: absentmotion-template-lirik-foto
description: Skill opsional untuk merancang template lirik + foto bergaya Liquid Glass / 3D card yang rapi, user-friendly, dan kompatibel AbsentMotion (.absproj / .xml) serta Alight Motion (.xml).
---

# Skill Opsional: Template Lirik & Foto (Liquid Glass / 3D Card)

Panduan kreatif & UX opsional (selalu tunduk pada arahan prompt user).

## 1. Struktur Layer User-Friendly
- Kelompokkan tiap adegan kartu dalam **`nullobj` (parent group)** agar kartu, header, foto, border, dan lirik bergerak serempak tanpa *drift*.
- **Slot Foto (terdeteksi di `Use Template` sekaligus bebas geser/zoom di editor):**
  - Gunakan **2–3 layer terpisah**:
    1. `"[FRAME] Mask Foto 01"` — shape `.roundrect` / `.circle` di bawah.
    2. `"GANTI FOTO 01"` — layer foto di atas dengan `"clipping_mask": true` (`fillType="media"` memakai gambar placeholder PNG/JPG).
    3. `"[BORDER] Frame Foto 01"` — border tipis opsional di atas agar sudut frame selalu tajam.
- **Mode Template Siap Ganti (`--as-template`):**
  - Bila user ingin file `.absproj` otomatis masuk ke tab **`Templates → Use Template`** (bukan `Projects`), bungkus dengan `pack_absproj.py ... --as-template` (menghapus `"format": "absentmotion-package"` dari `manifest.json`).
  - Karena `Use Template` menampilkan **semua** layer `fillType="media"` (kecuali `<audio>`), **buat elemen dekorasi statis** (background, tekstur dot-grid/grain, ornamen, ikon) dengan **shape / `<gradient>` / `<path-stroke>` / blur orbs native** agar hanya slot foto user yang muncul di daftar **`Media slots`**.
- Beri nama **teks lirik** yang mudah dicari (mis. `"LIRIK 01"`, `"LIRIK 02"`, `"JUDUL LAGU"`).

## 2. Aturan Visual Teruji (`calibration_profile.json`)
- **Background bersih:** pakai `<gradient type="linear">` gelap/berkarakter + 2 lingkaran `gaussianblur` (`oscillate2`) lembut. **Hindari `fourcolorgradient`** jika template juga ditargetkan untuk Alight Motion asli.
- **Kaca membulat (`effect.glass`) vs miring 3D (`flip3`):**
  - Untuk kartu **rounded *Liquid Glass* mulus**: pakai `effect.glass` + `<border inside>` + `<shadow outside>` **tanpa** menumpuk `flip3` di layer yang sama.
  - Untuk kartu **miring 3D tajam dengan kilau specular**: pakai `flip3` (`zdist` aman `0.45–0.60`, `crop: 0.0`, `locallyApplied: true`).
- **Teks terbaca cepat:** pakai **maks 1–2 font family** (mis. `Roboto` weight `400/500/700`), sisakan ruang kosong rapi, beri jeda baca (`hold`) nyaman, dan hindari dua baris lirik bertumpuk pada ruang dan waktu yang sama.
- **Efek non-Pro bila menargetkan AM gratis:** utamakan `glass`, `gaussianblur`, `softglow`, `swing2`, `oscillate2`, `pulsate2`, `textprogress`, `textrand`, `motionblur`, `spin`, `shake2`, `vignette`, dan tag native `<border>`, `<shadow>`, `<path-stroke>`.

## 3. QA Visual Wajib Sebelum Kirim
1. Jalankan `python3 scripts/am_builder.py scratch/scene.json --out output/template.xml`.
2. Jalankan `python3 scripts/render_qa_sheet.py output/template.xml scratch/qa_sheet.png`.
3. Periksa `scratch/qa_sheet.png`: pastikan teks tidak kepotong/nabrak, kartu proporsional di dalam kanvas, transisi antar adegan bersih, dan slot foto jelas posisinya.
4. Perbaiki `scratch/scene.json` dan ulangi jika masih ada kekurangan.

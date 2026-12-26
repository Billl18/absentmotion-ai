---
name: absentmotion-kinetic-director
description: Skill eksekusi Stage 2 yang membimbing AI bekerja seperti motion designer manusia — merencanakan fokus kamera per beat (camera_beats), menyiapkan aset visual kaya bila diperlukan, merasakan hasil lewat motion_probe & transition strips, lalu bereksperimen/compare/revert sampai terasa hidup.
---

# Kinetic Director — Human-Style Motion Craft

Panduan kerja fleksibel untuk menciptakan motion graphics yang **terasa hidup & disengaja**. Bebas berimprovisasi sesuai gaya dan kebutuhan proyek; jadikan data fisika dan visual nyata sebagai kompas, bukan batasan kaku.

## 1. Berpikir Seperti Motion Designer Manusia (Loop 2–3 Putaran)
Jangan berhenti pada *build* pertama yang lolos sintaks. Bekerjalah seperti editor yang *nge-feeling*:
1. **Pass 1 — Bangun Utuh (`v1`):**
   - Wujudkan ide/konsep (atau `concept_spec.json`) secara lengkap: bila konsep memang membutuhkan elemen visual kaya (ilustrasi, tekstur, objek), **buat prompt gambar yang spesifik** lalu generate ke `scratch/media/` (bukan kotak polos asal jadi).
   - Simpan snapshot: `python3 scripts/qa_version.py snapshot v1 --scene scratch/scene.json --xml output/hasil.xml --qa scratch/qa_sheet.png --transitions scratch/qa_transitions.png --probe scratch/probe.json --note "pass 1 draft"`.
2. **Pass 2 — Rasakan & Kritik Sendiri:**
   - Buka **`qa_sheet.png`**, **`qa_transitions.png`**, dan **`probe.json`** (opsional **`preview.gif`**).
   - Tanyakan dengan jujur:
     - *Apakah kamera terasa bergerak mengikuti pusat perhatian (kata kunci / detail foto / objek baru), atau justru diam di tengah?*
     - *Apakah tiap perpindahan terasa mengalir mulus (tanpa lompatan patah), dan saat diam masih ada napas gerak halus?*
     - *Apakah kedalaman (bayangan, blur lembut, motion blur, layer foreground/background) sudah terasa?*
     - *Apakah ada bagian yang terlalu padat atau terlalu kosong, atau teks yang mepet/hilang kontras?*
     - *Kalau ditambah 1 elemen aksen (mis. coretan, panah, depth blur) atau dihapus 1 elemen yang mengganggu, mana yang lebih enak dilihat?*
   - Terapkan perubahan → rebuild → probe & QA ulang → `snapshot v2` → **`qa_version.py compare v1 v2 --out scratch/compare_v1_v2.png`**.
3. **Keep Better atau Revert:**
   - Lihat hasil `compare_v1_v2.png` dan selisih metrik `probe.json`. Jika eksperimen justru memperburuk rasa gerak atau keterbacaan, **jangan ragu `qa_version.py revert v1`** lalu coba ide lain!

## 2. Tracking Fokus Kamera (`world_camera` + `camera_beats`)
Gunakan **1 kanvas dunia berkelanjutan** agar transisi dan fokus terasa menyatu:
- Gunakan **`beats[]`** (di dalam station atau global) untuk menuntun mata penonton pada momen penting dengan 3 peran kamera:
  - **`highlight`** (`whip_silk` — *smooth push-in* dengan deselerasi halus, bukan *smash* berhenti mendadak!): mendekati kata kunci, objek, atau detail foto.
  - **`reveal`** (`snap_out`): *pull-back* membuka ruang dan memperlihatkan hubungan antar elemen.
  - **`move`** (`whip_sym` — `cubicBezier 0.76 0.0 0.14 1.0`): meluncur mulus; durasi otomatis melar sesuai jarak (sekitar `340–680 ms`) agar tidak terasa *strobing*.
  - *(`smash_in` hanya dipakai bila kamera menembus *hard cut*/kilatan transisi — hindari mendarat di atas teks dengan `smash_in`!)*
- Beri **background dunia tunggal kontinu** (`0..totalTime`) untuk permukaan yang sama (mis. kertas grid/lantai meja) — hindari menumpuk 5–6 potongan gambar background terpisah yang rawan memunculkan garis sambungan atau terpotong `endTime` saat masih terlihat kamera.
- Pasang efek **`motionblur`** pada elemen besar/utama bila melintasi kamera cepat agar transisi tidak patah.
- **Aksen presisi:** pakai `"attach_to": "<id_target>"` + `"attach_offset": [dx, dy]` agar lingkaran sorot, garis bawah, atau strip kertas otomatis menempel tepat di posisi teks/objek targetnya.

## 3. Aset, Kedalaman, & Kerapian Teknis
- **Latar penuh (*overscan*):** gambar latar `1.3×–1.5×` ukuran kanvas (`full_bleed_bg: true`), format JPEG/WebP ringan; PNG transparan khusus untuk *cutout*.
- **EmbedScene:** bungkus kelompok multi-layer kompleks ke `embedScene`, dan selalu tulis `transform.location` eksplisit dengan pusat `[iw/2, ih/2, 0]`.
- **Pivot:** bila membutuhkan titik putar khusus, kompensasikan offset `-pivot` di `location` (previewer belum menampilkan offset `pivot`).
- **Mode Template (`--as-template`):** pada AbsentMotion asli, seluruh layer `fillType="media"` ikut tampil di `Media slots`; pakai elemen shape/gradient/path-stroke native untuk dekorasi yang tidak boleh diubah user.
- **Linter fisika & keterbacaan:** baca setiap `[LINT]` dari `am_builder.py` — khususnya **`CAM_TELEPORT`**, **`UNPARENTED_GROUP`**, **`TEXT_OVERFLOW`**, **`BG_OVERSCAN`**, dan **`DEPTH_FLAT`**.

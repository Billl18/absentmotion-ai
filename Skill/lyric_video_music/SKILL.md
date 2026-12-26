---
name: absentmotion-lyric-video-music
description: Skill khusus untuk Lyric Video Music yang mengalir mulus seperti Steadicam — memakai spline_mode steadicam kontinu (tanpa berhenti v=0 di tiap pemberhentian), sway lembut pada nada panjang, 1 kanvas latar dunia utuh, dan tracking fokus lirik per beat.
---

# Skill Opsional: Lyric Video Music (Steadicam Flow)

Gunakan skill ini **khusus untuk video lirik musik yang mengalir** (bukan gaya *hard-cut* trailer/cinematic cepat yang memang sengaja berhenti tajam).

## 1. Kenapa Video Lirik Sering Terasa Nyendat
Kalau kamera memakai keyframe `cubicBezier` terpisah per stasiun (`move → drift → move`), kecepatan jatuh ke `0 px/s` tepat saat *"nyampe"* dan *"mau berangkat lagi"*. Pada lagu yang mengalir, otak langsung merasakan jeda tersebut sebagai gerakan kaku.

## 2. Mode Wajib untuk Aliran Mulus (`world_camera`)
Aktifkan baker **`steadicam`** di `scratch/scene.json`:
```json
"world_camera": {
  "spline_mode": "steadicam",
  "sample_ms": 100,
  "sustain_sway": true,
  "sway_px": 10,
  "sway_rot_deg": 0.55,
  "stations": [ ... ]
}
```
- **`spline_mode: "steadicam"`** mengubah semua titik kamera menjadi kurva **C¹ Hermite kontinu** (baked per `100 ms`), sehingga kecepatan **tidak pernah jatuh kaku ke `0`** saat melintasi tiap pemberhentian lirik/objek — kamera melengkung halus seperti *Steadicam/drone*.
- **`sustain_sway: true`** memberi goyangan napas super halus pada nada panjang atau jeda instrumen sehingga layar tetap terasa hidup.
- **Pacing sesuai nyanyian:** tidak semua kata harus berhenti lama; pada frasa yang menyambung, biarkan kamera terus mengalir ke fokus berikutnya memakai `beats[]` (`highlight` / `reveal` / `move`) dan jaga kecepatan wajar (`<= ~3.5 px/ms`) untuk perpindahan panjang.

## 3. Kesatuan Dunia & Elemen Lirik
- **1 Background Dunia Utuh (`0..totalTime`):** bila satu permukaan berulang di banyak adegan (mis. kertas grid, meja, langit, tekstur), buat **1 layer latar raksasa kontinu** — hindari memecah menjadi beberapa kotak terpisah yang rawan memunculkan garis sambungan atau terpotong `endTime` saat masih terlihat kamera.
- **Transisi Objek Mengalir:** biarkan elemen masuk/keluar memakai kurva settle lembut (`snap_out: cubicBezier 0.22 1.0 0.36 1.0` atau `overshoot_soft`), serta fade lembut bila sebuah permukaan memang harus berganti.
- **Aksen & Sub-Komposisi Presisi:** pakai `"attach_to": "<id_target>"` untuk garis/lingkaran/highlight kata, tulis `"transform.location": [iw/2, ih/2, 0]` eksplisit di dalam `<embedScene>`, dan hindari memotong 1 kata ke dalam 2 `embedScene` kecil yang saling menimpa.

## 4. Verifikasi Rasa Aliran
1. Build dengan `am_builder.py scratch/scene.json --out output/hasil.xml --strict`.
2. Cek `qa_sheet.png`, `qa_transitions.png`, dan `motion_probe.py` (`teleports=0`, kurva `C¹` mengalir rata).
3. *(Bila `spline_mode: "steadicam"` aktif, gunakan `qa_transitions.png` dan `preview.gif` untuk memastikan tidak ada sambungan latar atau tepi hitam yang bocor saat kamera mengayun.)*

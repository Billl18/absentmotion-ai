#!/usr/bin/env python3
"""
Ultra-light audio rhythm analyzer (pure ffmpeg + numpy + scipy — NO librosa/numba needed!).
Designed for fast execution inside Gemini Web App sandboxes as a fallback when no
Stage 1 WhisperX `audio_map.json` was supplied.

Handles weird TikTok AAC channel layouts (e.g. LFE+LFE2) cleanly.

Usage:
  python3 scripts/analyze_audio_lite.py input.mp3 --out scratch/audio_map.json [--start 0 --duration 30]
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks


def decode_mono_wav(audio_path: Path, out_wav: Path, sr: int = 22050, start_s: float = None, dur_s: float = None):
    base = ["ffmpeg", "-y", "-v", "error"]
    if start_s and start_s > 0:
        base += ["-ss", str(start_s)]
    base += ["-i", str(audio_path)]
    if dur_s and dur_s > 0:
        base += ["-t", str(dur_s)]
    cmds = [
        base + ["-vn", "-af", f"aformat=sample_fmts=fltp:sample_rates={sr},pan=mono|c0=0.5*c0+0.5*c1", str(out_wav)],
        base + ["-vn", "-guess_layout_max", "0", "-ac", "1", "-ar", str(sr), str(out_wav)],
    ]
    for cmd in cmds:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 100:
            return
    raise RuntimeError(f"ffmpeg decode failed for {audio_path}: {r.stderr.strip()}")


def analyze(wav_path: Path) -> dict:
    sr, raw = wavfile.read(str(wav_path))
    y = raw.astype(np.float32)
    if y.ndim > 1:
        y = y.mean(axis=1)
    max_abs = np.max(np.abs(y)) or 1.0
    y = y / max_abs
    dur_ms = int(round(len(y) / sr * 1000))

    hop = 512
    win = 1024
    n_frames = max(1, (len(y) - win) // hop)
    frames = np.lib.stride_tricks.as_strided(
        y,
        shape=(n_frames, win),
        strides=(y.strides[0] * hop, y.strides[0]),
    )
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    # Positive RMS flux as a fast onset envelope
    env = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
    env = env / (np.max(env) + 1e-9)
    frame_rate = sr / hop

    onset_idx, _ = find_peaks(env, height=max(0.18, float(np.percentile(env, 80))), distance=int(0.12 * frame_rate))
    onsets_ms = [int(round(i / frame_rate * 1000)) for i in onset_idx]

    energy_idx, _ = find_peaks(rms, height=float(np.percentile(rms, 82)), distance=int(0.28 * frame_rate))
    energy_peaks_ms = [int(round(i / frame_rate * 1000)) for i in energy_idx]

    # Autocorrelation BPM estimate over 70..180 BPM
    ac = np.correlate(env - env.mean(), env - env.mean(), mode="full")[len(env) - 1:]
    min_lag = max(1, int(frame_rate * 60.0 / 180.0))
    max_lag = min(len(ac) - 1, int(frame_rate * 60.0 / 70.0))
    if max_lag > min_lag:
        best_lag = min_lag + int(np.argmax(ac[min_lag:max_lag + 1]))
        bpm = round(60.0 * frame_rate / best_lag, 1)
    else:
        bpm = None

    beats_ms = []
    if bpm and bpm > 0:
        period_ms = 60000.0 / bpm
        phase_ms = onsets_ms[0] if onsets_ms else 0.0
        t = phase_ms
        while t < dur_ms:
            beats_ms.append(int(round(t)))
            t += period_ms

    return {
        "alignment_engine": "lite-ffmpeg-scipy",
        "bpm": bpm,
        "duration_ms": dur_ms,
        "beats_ms": beats_ms,
        "onsets_ms": onsets_ms,
        "energy_peaks_ms": energy_peaks_ms,
        "words": [],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio_path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=float, default=None)
    ap.add_argument("--duration", type=float, default=None)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "mono.wav"
        decode_mono_wav(Path(args.audio_path).resolve(), wav, sr=22050, start_s=args.start, dur_s=args.duration)
        data = analyze(wav)
    data["source_audio"] = str(Path(args.audio_path).resolve())
    data["trim_start_s"] = args.start or 0.0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"AUDIO_LITE_OK: {out} | bpm={data['bpm']} | dur={data['duration_ms']}ms | beats={len(data['beats_ms'])} | onsets={len(data['onsets_ms'])}")


if __name__ == "__main__":
    main()

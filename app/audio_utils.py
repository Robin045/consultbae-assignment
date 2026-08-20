"""
Audio feature extraction for Task 3 (mini audio collection app).
Uses pydub (backed by ffmpeg, which IS installed in this environment)
so any common format works -- WAV from browser recording, or MP3/OGG/
M4A/WebM from file upload -- without needing format-specific code.
"""
import os
from pydub import AudioSegment


def extract_features(file_path):
    """Returns a dict: duration_sec, sample_rate_hz, bitrate_kbps,
    loudness_db, noise_floor_db, estimated_snr_db.

    duration_sec, sample_rate_hz : straight from the decoded audio.
    bitrate_kbps  : (file size in bits) / duration -- the *actual*
        data rate of the stored file (meaningful for compressed
        formats, unlike a theoretical PCM bitrate).
    loudness_db   : overall loudness as dBFS (decibels relative to
        full scale) -- pydub computes this from the RMS of the
        samples. Always <= 0; closer to 0 = louder.
    noise_floor_db / estimated_snr_db (bonus quality estimate):
        splits the clip into 100ms chunks, takes the quietest 10th
        percentile of chunk-loudness as a rough noise floor, and
        reports overall loudness minus that as an estimated
        signal-to-noise ratio. A crude proxy for recording quality,
        not a proper noise-analysis algorithm.
    """
    audio = AudioSegment.from_file(file_path)

    duration_sec = len(audio) / 1000.0
    sample_rate_hz = audio.frame_rate

    file_size_bits = os.path.getsize(file_path) * 8
    bitrate_kbps = round((file_size_bits / duration_sec) / 1000, 1) if duration_sec > 0 else None

    loudness_db = round(audio.dBFS, 1) if audio.dBFS != float("-inf") else None

    # Bonus: rough noise-floor / SNR estimate
    chunk_ms = 100
    chunk_dbs = []
    for start in range(0, len(audio), chunk_ms):
        chunk = audio[start:start + chunk_ms]
        if len(chunk) > 0 and chunk.dBFS != float("-inf"):
            chunk_dbs.append(chunk.dBFS)
    noise_floor_db = None
    estimated_snr_db = None
    if chunk_dbs:
        sorted_dbs = sorted(chunk_dbs)
        idx = max(0, int(len(sorted_dbs) * 0.10) - 1)
        noise_floor_db = round(sorted_dbs[idx], 1)
        if loudness_db is not None:
            estimated_snr_db = round(loudness_db - noise_floor_db, 1)

    return {
        "duration_sec": round(duration_sec, 2),
        "sample_rate_hz": sample_rate_hz,
        "bitrate_kbps": bitrate_kbps,
        "loudness_db": loudness_db,
        "noise_floor_db": noise_floor_db,
        "estimated_snr_db": estimated_snr_db,
    }

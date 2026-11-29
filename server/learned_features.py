"""Feature path for locally trained chord models (16 kHz, 128-bin log-mel)."""

from __future__ import annotations

import numpy as np


def build_features(
    audio: np.ndarray,
    args: dict,
    mel_filter_bank: np.ndarray,
    window: np.ndarray,
) -> np.ndarray:
    """Compute grouped log-mel features: (steps, 1, 128, 16) at 0.128 s/step."""
    import librosa

    sample_rate = int(args.get("resample_freq", 16000))
    n_fft = int(args.get("mel_n_fft", 2048))
    hop = int(args.get("mel_hop_length", 256))
    stft = librosa.stft(audio, n_fft=n_fft, hop_length=hop, window=window)
    mel = np.asarray(mel_filter_bank, dtype=float) @ (np.abs(stft) ** 2)
    log_mel = np.log1p(mel / float(args.get("eps", 1.0)))
    # Local normalization: a moving mean over ~1 s, as a stand-in for the
    # app's native local-norm stage (exact parameters unavailable).
    radius = max(1, int(round(sample_rate / hop)))
    kernel = np.ones(2 * radius + 1) / (2 * radius + 1)
    padded = np.pad(log_mel, ((0, 0), (radius, radius)), mode="edge")
    local_mean = np.stack(
        [np.convolve(padded[band], kernel, mode="valid") for band in range(padded.shape[0])]
    )
    normalized = log_mel - local_mean[:, : log_mel.shape[1]]
    group = int(args.get("group_frame_number", 16))
    frame_step = int(args.get("group_hop_frame_number", 8))
    if normalized.shape[1] < group:
        normalized = np.pad(normalized, ((0, 0), (0, group - normalized.shape[1])))
    steps = 1 + (normalized.shape[1] - group) // frame_step
    groups = np.stack(
        [
            normalized[:, index * frame_step : index * frame_step + group]
            for index in range(steps)
        ]
    )
    return groups[:, None, :, :].astype("float32")



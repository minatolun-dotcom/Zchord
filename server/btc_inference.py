"""Offline BTC (Bi-directional Transformer for Chords) inference helpers.

This module ports the local, offline inference path of the MIT-licensed
ChordMiniModel reference implementation (https://github.com/ptnghia-j/ChordMiniModel,
MIT License; see the upstream ``LICENSE`` file) so the Zchord backend can run
real chord recognition from locally held checkpoints with no network access.

Vendored source mapping (Task 1):
- ``src/evaluation/utils/common.py``    -> ``compute_btc_features``, ``majority_filter``
- ``src/evaluation/utils/inference.py``  -> ``predict_sliding_windows``,
  ``resolve_effective_overlap_ratio``
- ``src/utils/chords.py``                -> ``idx_to_symbol`` (170-class vocabulary,
  ``idx2voca_chord``)
- ``src/models/btc_model.py``            -> ``BTCModel``
- ``src/models/common/*.py``             -> transformer building blocks, temporal
  smoothing and checkpoint statistics

The ports below are adapted (not verbatim copies) for the Zchord offline engine
and use the pinned values: sample rate 22050, hop length 2048, 144-bin CQT with
24 bins per octave from C1, 108-frame sliding windows, majority kernel 9 and a
170-class vocabulary.

No network access happens at import time.
"""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

import librosa
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

# --- Pinned BTC feature / inference facts ---------------------------------
SAMPLE_RATE = 22050
HOP_LENGTH = 2048
FRAME_DURATION_S = HOP_LENGTH / SAMPLE_RATE
N_BINS = 144
BINS_PER_OCTAVE = 24
FMIN_HZ = librosa.note_to_hz("C1")

SEQ_LEN = 108
KERNEL_SIZE = 9
N_CLASSES = 170
SILENCE_INDEX = 169
UNKNOWN_INDEX = 168

DEFAULT_BTC_CHECKPOINT = Path("data/models/btc_model_large_voca.pt")
ZCHORD_BTC_CHECKPOINT = os.environ.get("ZCHORD_BTC_CHECKPOINT", str(DEFAULT_BTC_CHECKPOINT))

# --- Checkpoint / model defaults --------------------------------------------
DEFAULT_BTC_CONFIG: dict = {
    "feature_size": N_BINS,
    "num_chords": N_CLASSES,
    "seq_len": SEQ_LEN,
    "hidden_size": 128,
    "num_layers": 8,
    "num_heads": 4,
    "total_key_depth": 128,
    "total_value_depth": 128,
    "filter_size": 128,
    "input_dropout": 0.2,
    "layer_dropout": 0.2,
    "attention_dropout": 0.2,
    "relu_dropout": 0.2,
}


@contextlib.contextmanager
def _suppress_stderr():
    """Suppress noisy stderr output from third-party audio backends."""
    try:
        stderr_fd = sys.stderr.fileno()
    except Exception:
        yield
        return

    original = os.dup(stderr_fd)
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, stderr_fd)
        os.close(devnull)
        yield
    finally:
        os.dup2(original, stderr_fd)
        os.close(original)


# --- Chord vocabulary (idx2voca_chord port) -------------------------------
_PITCH_CLASS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_QUALITY_LIST = [
    "min", "maj", "dim", "aug", "min6", "maj6", "min7", "minmaj7",
    "maj7", "7", "dim7", "hdim7", "sus2", "sus4",
]
_PREFERRED_SPELLING_MAP = {
    "Bb": "A#", "Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#",
}


def _build_idx_to_chord() -> dict:
    mapping: dict[int, str] = {}
    for root_idx in range(12):
        default_name = _PITCH_CLASS[root_idx]
        root = _PREFERRED_SPELLING_MAP.get(default_name, default_name)
        for quality_idx, quality in enumerate(_QUALITY_LIST):
            idx = root_idx * 14 + quality_idx
            mapping[idx] = root if quality == "maj" else f"{root}:{quality}"
    mapping[SILENCE_INDEX] = "N"
    mapping[UNKNOWN_INDEX] = "X"
    return mapping


_IDX_TO_CHORD = _build_idx_to_chord()


def idx_to_symbol(index: int) -> str:
    """Map a frame-level BTC class index to its chord symbol.

    Index ``0`` is the first quality of the reference list (minor), ``1`` is the
    bare major chord, ... ``168`` is the unknown/no-chord-agnostic ``X`` state and
    ``169`` is the silence ``N`` state.  Unmapped indices fall back to ``N``.
    """
    return str(_IDX_TO_CHORD.get(int(index), _IDX_TO_CHORD[SILENCE_INDEX]))


# --- Feature extraction ----------------------------------------------------
def compute_btc_features(wav_path: Path) -> tuple[np.ndarray, float]:
    """Return the log-CQT frame matrix ``(n_frames, 144)`` and the frame duration.

    The matrix is the log magnitude CQT (``log(abs(cqt) + 1e-6)``) transposed to
    frames x bins, matching the reference inference pipeline.  The frame duration
    is derived from the pinned hop length and sample rate: ``2048 / 22050``.
    """
    with _suppress_stderr():
        audio, sample_rate = librosa.load(str(wav_path), sr=SAMPLE_RATE)
    cqt = librosa.cqt(
        audio,
        sr=sample_rate,
        n_bins=N_BINS,
        bins_per_octave=BINS_PER_OCTAVE,
        hop_length=HOP_LENGTH,
        fmin=FMIN_HZ,
    )
    frame_duration = float(HOP_LENGTH) / float(SAMPLE_RATE)
    features = np.log(np.abs(cqt) + 1e-6).T.astype(np.float32)
    return features, frame_duration


# --- Temporal smoothing / majority filter ---------------------------------
def majority_filter(indices: np.ndarray, kernel_size: int) -> np.ndarray:
    """Apply a categorical majority filter to frame-wise class indices."""
    values = np.asarray(indices, dtype=np.int64)
    if values.ndim != 1 or values.size == 0:
        return values.copy()

    kernel_size = max(1, int(kernel_size))
    if kernel_size % 2 == 0:
        kernel_size += 1
    if kernel_size == 1 or values.size < kernel_size:
        return values.copy()

    pad = kernel_size // 2
    padded = np.pad(values, (pad, pad), mode="edge")
    filtered = np.empty_like(values)

    for idx in range(values.size):
        window = padded[idx:idx + kernel_size]
        labels, counts = np.unique(window, return_counts=True)
        max_count = counts.max()
        candidates = labels[counts == max_count]
        center = values[idx]
        filtered[idx] = center if center in candidates else int(candidates[0])

    return filtered


# --- Sliding-window vote prediction ---------------------------------------
def resolve_effective_overlap_ratio(
    model_type: str,
    use_overlap: bool | None = None,
    overlap_ratio: float | None = None,
    fallback_overlap_ratio: float = 0.5,
    chordnet_defaults: bool = False,
) -> float:
    if use_overlap is False:
        return 0.0
    if overlap_ratio is not None:
        return min(max(float(overlap_ratio), 0.0), 0.99)
    if use_overlap:
        return float(fallback_overlap_ratio)
    if chordnet_defaults and model_type == "ChordNet":
        return float(fallback_overlap_ratio)
    return 0.0


def predict_sliding_windows(
    model,
    features: np.ndarray,
    mean: np.ndarray,
    std: np.ndarray,
    seq_len: int = SEQ_LEN,
    kernel_size: int = KERNEL_SIZE,
    *,
    batch_size: int = 1,
    model_type: str = "BTC",
    n_classes: int = N_CLASSES,
    vote_aggregation: str = "hard",
    use_overlap: bool | None = None,
    overlap_ratio: float | None = None,
    smooth_logits: bool = False,
    smooth_predictions: bool = False,
    use_gaussian: bool = False,
) -> np.ndarray:
    """Predict per-frame class indices by sliding-window vote accumulation.

    Windows of ``seq_len`` frames are slid over the frame matrix; frames covered
    by more than one window accumulate votes (majority wins).  With
    ``smooth_predictions`` the final per-frame indices pass through a majority
    filter of ``kernel_size``.
    """
    feature_matrix = np.asarray(features, dtype=np.float32)
    if feature_matrix.ndim != 2 or feature_matrix.size == 0:
        return np.array([], dtype=np.int64)

    original_num_frames = int(feature_matrix.shape[0])
    seq_len = max(1, int(seq_len))
    kernel_size = max(1, int(kernel_size))
    if kernel_size % 2 == 0:
        kernel_size += 1

    remainder = original_num_frames % seq_len
    num_pad = 0 if remainder == 0 else seq_len - remainder
    padded_feature_matrix = feature_matrix
    if num_pad > 0:
        padded_feature_matrix = np.pad(
            feature_matrix,
            ((0, num_pad), (0, 0)),
            mode="constant",
        )

    effective_overlap_ratio = resolve_effective_overlap_ratio(
        model_type,
        use_overlap,
        overlap_ratio,
        0.5,
        False,
    )
    stride = max(1, int(seq_len * (1.0 - effective_overlap_ratio))) if effective_overlap_ratio > 0 else seq_len

    padded_frames = int(padded_feature_matrix.shape[0])
    num_instances = max(1, ((padded_frames - seq_len) // stride) + 1)
    starts = [stride * idx for idx in range(num_instances)]

    vote_accumulator = np.zeros((original_num_frames, n_classes), dtype=np.float32)
    vote_counts = np.zeros(original_num_frames, dtype=np.int32)
    device = next(model.parameters()).device
    mean_tensor = torch.as_tensor(mean, dtype=torch.float32, device=device)
    std_tensor = torch.as_tensor(std, dtype=torch.float32, device=device)
    use_model_smoothing = model_type == "ChordNet" or smooth_logits
    base_model = getattr(model, "module", model)

    with torch.no_grad():
        model.eval()

        for batch_start in range(0, len(starts), batch_size):
            batch_windows = []
            batch_meta = []

            for start_frame in starts[batch_start:batch_start + batch_size]:
                end_frame = start_frame + seq_len
                if end_frame > padded_frames:
                    continue
                valid_len = min(seq_len, max(0, original_num_frames - start_frame))
                if valid_len <= 0:
                    continue
                batch_windows.append(padded_feature_matrix[start_frame:end_frame])
                batch_meta.append((start_frame, valid_len))

            if not batch_windows:
                continue

            feature_tensor = torch.from_numpy(np.stack(batch_windows)).float().to(device)
            feature_tensor = (feature_tensor - mean_tensor) / (std_tensor + 1e-8)

            if vote_aggregation in ("logit", "prob"):
                outputs = model(feature_tensor)
                logits = outputs[0] if isinstance(outputs, tuple) else outputs
                if use_model_smoothing and hasattr(base_model, "_apply_temporal_smoothing"):
                    logits = base_model._apply_temporal_smoothing(logits, kernel_size, use_gaussian)
                scores = torch.softmax(logits, dim=-1) if vote_aggregation == "prob" else logits
                score_array = scores.detach().cpu().numpy()

                for local_idx, (start_frame, valid_len) in enumerate(batch_meta):
                    vote_accumulator[start_frame:start_frame + valid_len] += score_array[local_idx, :valid_len]
                    vote_counts[start_frame:start_frame + valid_len] += 1
                continue

            prediction_tensor = model.predict(
                feature_tensor,
                per_frame=True,
                smooth=use_model_smoothing,
                kernel_size=kernel_size,
                use_gaussian=use_gaussian,
            )
            prediction_array = prediction_tensor.detach().cpu().numpy()

            for local_idx, (start_frame, valid_len) in enumerate(batch_meta):
                for offset in range(valid_len):
                    vote_accumulator[start_frame + offset, int(prediction_array[local_idx, offset])] += 1.0
                    vote_counts[start_frame + offset] += 1

    valid_mask = vote_counts > 0
    final_predictions = np.zeros(original_num_frames, dtype=np.int64)
    if np.any(valid_mask):
        final_predictions[valid_mask] = np.argmax(vote_accumulator[valid_mask], axis=1)

    if smooth_predictions and final_predictions.size >= kernel_size:
        final_predictions = majority_filter(final_predictions, kernel_size)

    return np.asarray(final_predictions, dtype=np.int64)


# --- Temporal smoothing (ChordNet-style, used by BTC via ``smooth_logits``) --
def _apply_temporal_smoothing(logits, kernel_size, use_gaussian=False):
    kernel_size = max(1, int(kernel_size))
    if kernel_size % 2 == 0:
        kernel_size += 1

    def _smooth_1d(logits_t):
        padding = kernel_size // 2
        if use_gaussian:
            sigma = kernel_size / 6.0
            x = torch.arange(kernel_size, dtype=logits_t.dtype, device=logits_t.device)
            x = x - kernel_size // 2
            gaussian_kernel = torch.exp(-0.5 * (x / sigma) ** 2)
            gaussian_kernel = gaussian_kernel / gaussian_kernel.sum()
            gaussian_kernel = gaussian_kernel.view(1, 1, -1)
            n_classes = logits_t.shape[1]
            gaussian_kernel = gaussian_kernel.expand(n_classes, 1, -1)
            return F.conv1d(F.pad(logits_t, (padding, padding), mode="replicate"), gaussian_kernel, groups=n_classes)
        return F.avg_pool1d(logits_t, kernel_size=kernel_size, stride=1, padding=padding)

    if logits.dim() == 3:
        logits_t = logits.transpose(1, 2)
        return _smooth_1d(logits_t).transpose(1, 2)
    if logits.dim() == 2:
        logits_t = logits.T.unsqueeze(0)
        return _smooth_1d(logits_t).squeeze(0).T
    return logits


# --- Vendored BTC model architecture ---------------------------------------
def _gen_bias_mask(max_length):
    np_mask = np.triu(np.full([max_length, max_length], -np.inf), 1)
    torch_mask = torch.from_numpy(np_mask).float()
    return torch_mask.unsqueeze(0).unsqueeze(1)


def _gen_timing_signal(max_length, channels, min_timescale=1.0, max_timescale=1.0e4):
    position = np.arange(max_length)
    num_timescales = channels // 2
    log_inc = np.log(float(max_timescale) / float(min_timescale)) / max(float(num_timescales) - 1, 1)
    inv = min_timescale * np.exp(np.arange(num_timescales).astype(np.float64) * -log_inc)
    scaled = np.expand_dims(position, 1) * np.expand_dims(inv, 0)
    signal = np.concatenate([np.sin(scaled), np.cos(scaled)], axis=1)
    signal = np.pad(signal, [[0, 0], [0, channels % 2]], "constant")
    signal = signal.reshape([1, max_length, channels])
    return torch.from_numpy(signal).float()


class _LayerNorm(nn.Module):
    def __init__(self, features, eps=1e-6):
        super().__init__()
        self.gamma = nn.Parameter(torch.ones(features))
        self.beta = nn.Parameter(torch.zeros(features))
        self.eps = eps

    def forward(self, x):
        mean = x.mean(-1, keepdim=True)
        std = x.std(-1, keepdim=True)
        return self.gamma * (x - mean) / (std + self.eps) + self.beta


class _SoftmaxOutputLayer(nn.Module):
    def __init__(self, hidden_size, output_size):
        super().__init__()
        self.output_size = output_size
        self.output_projection = nn.Linear(hidden_size, output_size)
        self.lstm = nn.LSTM(input_size=hidden_size, hidden_size=hidden_size // 2, batch_first=True, bidirectional=True)

    @property
    def fc(self):
        return self.output_projection

    def forward(self, hidden):
        return self.output_projection(hidden)


class _MultiHeadAttention(nn.Module):
    def __init__(self, input_depth, total_key_depth, total_value_depth, output_depth, num_heads, bias_mask=None, dropout=0.0, attention_map=False):
        super().__init__()
        if total_key_depth % num_heads != 0:
            raise ValueError(f"Key depth ({total_key_depth}) must be divisible by num_heads ({num_heads})")
        if total_value_depth % num_heads != 0:
            raise ValueError(f"Value depth ({total_value_depth}) must be divisible by num_heads ({num_heads})")
        self.attention_map = attention_map
        self.num_heads = num_heads
        self.query_scale = (total_key_depth // num_heads) ** -0.5
        self.bias_mask = bias_mask
        self.query_linear = nn.Linear(input_depth, total_key_depth, bias=False)
        self.key_linear = nn.Linear(input_depth, total_key_depth, bias=False)
        self.value_linear = nn.Linear(input_depth, total_value_depth, bias=False)
        self.output_linear = nn.Linear(total_value_depth, output_depth, bias=False)
        self.dropout = nn.Dropout(dropout)

    def _split_heads(self, x):
        B, L, D = x.shape
        return x.view(B, L, self.num_heads, D // self.num_heads).permute(0, 2, 1, 3)

    def _merge_heads(self, x):
        B, H, L, D = x.shape
        return x.permute(0, 2, 1, 3).contiguous().view(B, L, H * D)

    def forward(self, queries, keys, values):
        queries = self._split_heads(self.query_linear(queries))
        keys = self._split_heads(self.key_linear(keys))
        values = self._split_heads(self.value_linear(values))
        queries = queries * self.query_scale
        logits = torch.matmul(queries, keys.permute(0, 1, 3, 2))
        if self.bias_mask is not None:
            logits = logits + self.bias_mask[:, :, :logits.shape[-2], :logits.shape[-1]].type_as(logits)
        weights = F.softmax(logits, dim=-1)
        weights = self.dropout(weights)
        contexts = self._merge_heads(torch.matmul(weights, values))
        outputs = self.output_linear(contexts)
        if self.attention_map:
            return outputs, weights
        return outputs


class _Conv(nn.Module):
    def __init__(self, input_size, output_size, kernel_size, pad_type):
        super().__init__()
        padding = (kernel_size - 1, 0) if pad_type == "left" else (kernel_size // 2, (kernel_size - 1) // 2)
        self.pad = nn.ConstantPad1d(padding, 0)
        self.conv = nn.Conv1d(input_size, output_size, kernel_size=kernel_size, padding=0)

    def forward(self, inputs):
        return self.conv(self.pad(inputs.permute(0, 2, 1))).permute(0, 2, 1)


class _PositionwiseFeedForward(nn.Module):
    def __init__(self, input_depth, filter_size, output_depth, layer_config="ll", padding="left", dropout=0.0):
        super().__init__()
        layers = []
        sizes = [(input_depth, filter_size)] + [(filter_size, filter_size)] * (len(layer_config) - 2) + [(filter_size, output_depth)]
        for lc, s in zip(list(layer_config), sizes):
            if lc == "l":
                layers.append(nn.Linear(*s))
            elif lc == "c":
                layers.append(_Conv(*s, kernel_size=3, pad_type=padding))
            else:
                raise ValueError(f"Unknown layer type {lc}")
        self.layers = nn.ModuleList(layers)
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(dropout)

    def forward(self, inputs):
        x = inputs
        for i, layer in enumerate(self.layers):
            x = layer(x)
            if i < len(self.layers):
                x = self.relu(x)
                x = self.dropout(x)
        return x


class _SelfAttentionBlock(nn.Module):
    def __init__(self, hidden_size, total_key_depth, total_value_depth, filter_size, num_heads, bias_mask=None, layer_dropout=0.0, attention_dropout=0.0, relu_dropout=0.0, attention_map=False):
        super().__init__()
        self.attention_map = attention_map
        self.multi_head_attention = _MultiHeadAttention(hidden_size, total_key_depth, total_value_depth, hidden_size, num_heads, bias_mask, attention_dropout, attention_map)
        self.positionwise_convolution = _PositionwiseFeedForward(hidden_size, filter_size, hidden_size, layer_config="cc", padding="both", dropout=relu_dropout)
        self.dropout = nn.Dropout(layer_dropout)
        self.layer_norm_mha = _LayerNorm(hidden_size)
        self.layer_norm_ffn = _LayerNorm(hidden_size)

    def forward(self, inputs):
        x = inputs
        x_norm = self.layer_norm_mha(x)
        if self.attention_map:
            y, weights = self.multi_head_attention(x_norm, x_norm, x_norm)
        else:
            y = self.multi_head_attention(x_norm, x_norm, x_norm)
        x = self.dropout(x + y)
        x_norm = self.layer_norm_ffn(x)
        y = self.positionwise_convolution(x_norm)
        y = self.dropout(x + y)
        if self.attention_map:
            return y, weights
        return y


class _BiDirSelfAttention(nn.Module):
    def __init__(self, hidden_size, total_key_depth, total_value_depth, filter_size, num_heads, max_length, layer_dropout=0.0, attention_dropout=0.0, relu_dropout=0.0):
        super().__init__()
        fwd_params = (hidden_size, total_key_depth or hidden_size, total_value_depth or hidden_size, filter_size, num_heads, _gen_bias_mask(max_length), layer_dropout, attention_dropout, relu_dropout, True)
        self.attn_block = _SelfAttentionBlock(*fwd_params)
        bwd_params = (hidden_size, total_key_depth or hidden_size, total_value_depth or hidden_size, filter_size, num_heads, torch.transpose(_gen_bias_mask(max_length), dim0=2, dim1=3), layer_dropout, attention_dropout, relu_dropout, True)
        self.backward_attn_block = _SelfAttentionBlock(*bwd_params)
        self.linear = nn.Linear(hidden_size * 2, hidden_size)

    def forward(self, inputs):
        x, attn_list = inputs
        encoder_outputs, weights = self.attn_block(x)
        reverse_outputs, reverse_weights = self.backward_attn_block(x)
        outputs = torch.cat((encoder_outputs, reverse_outputs), dim=2)
        y = self.linear(outputs)
        attn_list = list(attn_list)
        attn_list.append(weights)
        attn_list.append(reverse_weights)
        return y, attn_list


class _BiDirSelfAttentionLayers(nn.Module):
    def __init__(self, embedding_size, hidden_size, num_layers, num_heads, total_key_depth, total_value_depth, filter_size, max_length=100, input_dropout=0.0, layer_dropout=0.0, attention_dropout=0.0, relu_dropout=0.0):
        super().__init__()
        self.timing_signal = _gen_timing_signal(max_length, hidden_size)
        self.max_length = max_length
        params = (hidden_size, total_key_depth or hidden_size, total_value_depth or hidden_size, filter_size, num_heads, max_length, layer_dropout, attention_dropout, relu_dropout)
        self.embedding_proj = nn.Linear(embedding_size, hidden_size, bias=False)
        self.self_attn_layers = nn.Sequential(*[_BiDirSelfAttention(*params) for _ in range(num_layers)])
        self.layer_norm = _LayerNorm(hidden_size)
        self.input_dropout = nn.Dropout(input_dropout)

    def forward(self, inputs):
        x = self.input_dropout(inputs[0])
        x = self.embedding_proj(x)
        if x.shape[1] != self.timing_signal.shape[1]:
            x = x + self.timing_signal[:, : x.shape[1], :].type_as(x)
        else:
            x = x + self.timing_signal.type_as(x)
        y, weights_list = self.self_attn_layers((x, []))
        y = self.layer_norm(y)
        return y, weights_list


class BTCModel(nn.Module):
    """BTC (Bi-directional Transformer for Chords) frame classifier."""

    def __init__(self, config=None):
        super().__init__()
        cfg = config if isinstance(config, dict) else dict(config or {})
        self.timestep = int(cfg.get("seq_len", SEQ_LEN))
        params = (
            int(cfg.get("feature_size", N_BINS)),
            int(cfg.get("hidden_size", 128)),
            int(cfg.get("num_layers", 8)),
            int(cfg.get("num_heads", 4)),
            int(cfg.get("total_key_depth", 128)),
            int(cfg.get("total_value_depth", 128)),
            int(cfg.get("filter_size", 128)),
            self.timestep,
            float(cfg.get("input_dropout", 0.2)),
            float(cfg.get("layer_dropout", 0.2)),
            float(cfg.get("attention_dropout", 0.2)),
            float(cfg.get("relu_dropout", 0.2)),
        )
        self.self_attn_layers = _BiDirSelfAttentionLayers(*params)
        self.output_layer = _SoftmaxOutputLayer(hidden_size=int(cfg.get("hidden_size", 128)), output_size=int(cfg.get("num_chords", N_CLASSES)))
        self.n_classes = self.output_layer.output_size

    def forward(self, x):
        if x.dim() == 4 and x.size(1) == 1:
            x = x.squeeze(1)
        max_chunk = self.timestep
        original_len = x.shape[1]
        if original_len == 0:
            nc = self.output_layer.output_size
            return torch.zeros(x.shape[0], 0, nc, device=x.device, dtype=x.dtype)
        chunks = []
        pos = 0
        while pos < original_len:
            chunk = x[:, pos:pos + max_chunk, :]
            if chunk.shape[1] < max_chunk:
                pad = torch.zeros(chunk.shape[0], max_chunk - chunk.shape[1], chunk.shape[2], device=x.device, dtype=x.dtype)
                chunk = torch.cat((chunk, pad), dim=1)
            attn_out, _ = self.self_attn_layers((chunk, []))
            chunks.append(attn_out)
            pos += max_chunk
        output = torch.cat(chunks, dim=1)[:, :original_len, :]
        return self.output_layer(output)

    def _apply_temporal_smoothing(self, logits, kernel_size, use_gaussian=False):
        return _apply_temporal_smoothing(logits, kernel_size, use_gaussian)

    def predict(self, x, per_frame=True, smooth=False, kernel_size=9, use_gaussian=False):
        with torch.no_grad():
            logits = self(x)
            if smooth and logits.dim() >= 2:
                logits = self._apply_temporal_smoothing(logits, kernel_size, use_gaussian)
            if logits.dim() == 3:
                if per_frame:
                    return logits.argmax(dim=2)
                return logits.mean(dim=1).argmax(dim=1)
            return logits.argmax(dim=1)


# --- Checkpoint loading -----------------------------------------------------
def _extract_normalization_stats(checkpoint, default_mean=0.0, default_std=1.0):
    mean = checkpoint.get("mean", default_mean)
    std = checkpoint.get("std", default_std)
    if "normalization" in checkpoint and isinstance(checkpoint["normalization"], dict):
        mean = checkpoint["normalization"].get("mean", mean)
        std = checkpoint["normalization"].get("std", std)
    if hasattr(mean, "item"):
        mean = float(mean.item())
    if hasattr(std, "item"):
        std = float(std.item())
    return float(mean), max(float(std), 1e-8)


def load_btc_model(path: Path | None = None) -> tuple[object, np.ndarray, np.ndarray]:
    """Load the BTC checkpoint plus its normalization statistics.

    Returns ``(model, mean, std)``.  Raises ``FileNotFoundError`` for a missing
    checkpoint path.

    The checkpoint location is resolved at call time (not import time) so
    runtime overrides such as ``ZCHORD_BTC_CHECKPOINT`` can be monkeypatched or
    changed per analysis.
    """
    override = os.environ.get("ZCHORD_BTC_CHECKPOINT") or ZCHORD_BTC_CHECKPOINT
    checkpoint_path = Path(path) if path is not None else Path(override)
    if not checkpoint_path.exists():
        raise FileNotFoundError(f"BTC checkpoint not found: {checkpoint_path}")

    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    state_dict = checkpoint.get("model_state_dict", checkpoint.get("model", checkpoint))
    if isinstance(state_dict, dict) and state_dict and next(iter(state_dict)).startswith("module."):
        state_dict = {k.replace("module.", ""): v for k, v in state_dict.items()}

    mean, std = _extract_normalization_stats(checkpoint)

    model = BTCModel(config=checkpoint.get("config") or DEFAULT_BTC_CONFIG).to("cpu")
    try:
        model.load_state_dict(state_dict)
    except RuntimeError:
        model.load_state_dict(state_dict, strict=False)

    model.eval()
    return model, np.asarray(mean, dtype=np.float64), np.asarray(std, dtype=np.float64)

# Chord.ai TFLite baseline (research only)

**Status: APPROXIMATE BASELINE.** This is not a Zchord accuracy claim and is not
part of CI. The script at `scripts/chordai_baseline.py` runs externally supplied
TFLite models to give stage 2 a target. Chord.ai's postprocessing lives in a
native library whose thresholds were not recovered, so the script's window
stitching and smoothing are our own and its numbers are not directly comparable
to the app's published behaviour.

## Licensing warning

The TFLite weights are proprietary and AES-encrypted inside `Chord ai.apk`.
They may be used for local research on audio you are authorized to use. Never
commit, bundle or ship them, and never present their outputs as a Zchord result.

## Required external inputs

- `--chord-model`, `--seq-model`, `--beats-model`: decrypted `.tflite` files.
- `--labels`: `labels_info.json` (744 `fine|simple` entries).
- `--args`, `--mel-filter`, `--window`: `args.json`, `mel_filter_bank.npy`,
  `window.npy` from the model `meta_infos` archive.
- `--audio-dir`, `--annotation-dir`: GuitarSet mono-mic WAVs and JAMS files.
- `--output`: markdown report path inside this checkout or `/tmp`.

`ai-edge-litert` 2.4.1 is a research-only dependency installed in the local
venv. It is deliberately absent from `requirements.txt`; the script exits with
a clear message when it is unavailable.

## Example

```bash
.venv/bin/python scripts/chordai_baseline.py \
  --chord-model /tmp/opencode/chordai/dec/model_model_december2023_chords/model_opt_None_batch_4_id_1158724.tflite \
  --seq-model /tmp/opencode/chordai/dec/model_model_december2023_chord_seq/model_opt_None_batch_1_seq_400_id_755556.tflite \
  --beats-model /tmp/opencode/chordai/dec/model_model_december2023_beats/model_opt_None_batch_1_seq_400_id_7202060.tflite \
  --labels /tmp/opencode/chordai/dec/meta_model_december2023_chords/labels_info.json \
  --args /tmp/opencode/chordai/dec/meta_model_december2023_chords/args.json \
  --mel-filter /tmp/opencode/chordai/dec/meta_model_december2023_chords/mel_filter_bank.npy \
  --window /tmp/opencode/chordai/dec/meta_model_december2023_chords/window.npy \
  --audio-dir data/guitarset/audio_mono-mic \
  --annotation-dir data/guitarset/annotations \
  --output /tmp/opencode/chordai-baseline.md
```

The report prints `APPROXIMATE BASELINE` and the track count. A missing model,
metadata or runtime dependency makes it fail with exit code 2 rather than
inventing a number.

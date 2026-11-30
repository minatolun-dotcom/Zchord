"""Export our trained learned model for the browser-only bundle.

Usage: python scripts/export_learned_onnx.py

Writes `web/public/models/learned.onnx` with inlined weights so ORT Web can
load it without external `.data` files. The mel/window binaries come from the
same training config and are copied by `scripts/make_browser_golden.py`'s
inputs (`data/models/learned_mel.npy`, `learned_window.npy`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import onnx
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.learned_model import build_model


def main() -> None:
    model = build_model()
    state = torch.load(ROOT / "data/models/learned.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(state)
    model.eval()

    output = Path(os.environ.get("ZCHORD_ONNX_OUTPUT", ROOT / "web/public/models/learned.onnx"))
    output.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(2, 1, 128, 16, dtype=torch.float32)
    torch.onnx.export(
        model,
        dummy,
        output,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
        do_constant_folding=True,
    )

    # ORT Web cannot read an external data file; inline the initializers.
    graph = onnx.load(output)
    onnx.save_model(graph, output, save_as_external_data=False)

    for name, source in (("mel.bin", "learned_mel.npy"), ("window.bin", "learned_window.npy")):
        values = np.load(ROOT / "data/models" / source).astype("float32")
        (output.parent / name).write_bytes(values.tobytes())
    print(f"wrote {output} and mel/window binaries")


if __name__ == "__main__":
    main()

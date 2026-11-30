"""Drive the built static site in headless Chromium and check golden parity.

Requires a running Chromium with remote debugging on port 9222 and a static
server on port 8900 serving `web/dist`:

  npm --prefix web run build
  cp data/guitarset/audio_mono-mic/00_BN1-129-Eb_comp_mic.wav web/dist/test.wav
  python3 -m http.server 8900 --directory web/dist
  chromium --headless --remote-debugging-port=9222
  python scripts/verify_browser.py

The script injects a Worker hook, uploads the WAV, waits for the result,
compares its symbols with tests/fixtures/browser-golden.json and captures
desktop/mobile screenshots under .impeccable/review/.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import time
import urllib.request
from pathlib import Path

try:
    import websockets
except ImportError:  # pragma: no cover - only the CDP paths need it
    websockets = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parents[1]

HOOK = r"""
(() => {
  window.__results = [];
  window.__workerErrors = [];
  const NativeWorker = window.Worker;
  window.Worker = class extends NativeWorker {
    constructor(...args) {
      super(...args);
      this.addEventListener("error", (event) => window.__workerErrors.push(event.message || String(event)));
      this.addEventListener("message", (event) => {
        if (event.data?.type === "result") window.__results.push(event.data);
      });
    }
  };
})();
"""

UPLOAD = """
(async () => {
  const response = await fetch(new URL('test.wav', document.baseURI));
  const blob = await response.blob();
  const file = new File([blob], 'test.wav', {type: 'audio/wav'});
  const input = document.querySelector('input[type=file]');
  const transfer = new DataTransfer();
  transfer.items.add(file);
  input.files = transfer.files;
  input.dispatchEvent(new Event('change', {bubbles: true}));
  return blob.size;
})()
"""


def assert_golden(result: dict, golden: dict, api_requests: list[str]) -> None:
    """Print the golden-parity summary and assert no /api calls + symbol parity."""
    print(f"api requests: {api_requests}")
    print(f"steps: {len(result['symbols'])} (golden {len(golden['symbols'])})")
    print(f"symbols match golden: {result['symbols'] == golden['symbols']}")
    print(f"key / bpm / meter: {result['key']} / {result['bpm']} / {result['meter']}")
    assert not api_requests, "browser mode made an /api request"
    assert result["symbols"] == golden["symbols"], "symbol parity with golden failed"


def http(method: str, url: str) -> dict | None:
    request = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(request, timeout=10) as response:
        raw = response.read()
        return json.loads(raw) if raw else None


async def verify(page_url: str) -> dict:
    golden = json.loads((ROOT / "tests/fixtures/browser-golden.json").read_text())["guitarset"]
    target = http("PUT", "http://127.0.0.1:9222/json/new?about:blank")
    assert target, "could not open a Chromium tab"
    calls = 0
    api_requests: list[str] = []

    async with websockets.connect(target["webSocketDebuggerUrl"], max_size=None) as ws:
        async def call(method: str, params: dict | None = None) -> dict:
            nonlocal calls
            calls += 1
            ident = calls
            await ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
            while True:
                message = json.loads(await ws.recv())
                if message.get("method") == "Network.requestWillBeSent":
                    url = message["params"]["request"]["url"]
                    if "/api/" in url:
                        api_requests.append(url)
                if message.get("id") == ident:
                    return message.get("result", {})

        await call("Network.enable")
        await call("Page.enable")
        await call("Runtime.enable")
        await call("Page.addScriptToEvaluateOnNewDocument", {"source": HOOK})
        await call("Page.navigate", {"url": page_url})
        await asyncio.sleep(3)
        started = time.perf_counter()
        await call("Runtime.evaluate", {"expression": UPLOAD, "awaitPromise": True})
        for _ in range(60):
            await asyncio.sleep(1)
            state = await call(
                "Runtime.evaluate",
                {
                    "expression": "window.__results?.length ? 'ready' : (document.querySelector('[role=alert]')?.textContent || 'working')",
                    "returnByValue": True,
                },
            )
            value = state["result"]["value"]
            if value == "ready":
                break
            if value not in ("working", None):
                raise RuntimeError(f"browser reported an error: {value}")
        elapsed = time.perf_counter() - started
        result = (
            await call(
                "Runtime.evaluate",
                {"expression": "window.__results?.[0] ?? null", "returnByValue": True},
            )
        )["result"]["value"]
        assert result, "worker never produced a result"

        print(f"analysis wall time: {elapsed:.1f}s")
        assert_golden(result, golden, api_requests)

        out = ROOT / ".impeccable/review"
        out.mkdir(parents=True, exist_ok=True)
        for name, metrics in (
            ("local-desktop", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False}),
            ("local-mobile", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True}),
        ):
            await call("Emulation.setDeviceMetricsOverride", metrics)
            await asyncio.sleep(1)
            shot = await call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
            (out / f"{name}.png").write_bytes(base64.b64decode(shot["data"]))
            print("saved", out / f"{name}.png")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8900/local.html")
    args = parser.parse_args()
    asyncio.run(verify(args.url))

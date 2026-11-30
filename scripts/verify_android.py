"""Verify the bundled Android app over WebView CDP with golden parity.

Installs web/android/app/build/outputs/apk/debug/app-debug.apk on an attached
device (see scripts/build_android.sh), launches it, enables WebView devtools,
discovers the webview_devtools_remote_<pid> socket from /proc/net/unix,
forwards adb tcp:9222 to it, connects to the existing page target, injects
HOOK, navigates to the bundled index.html, runs UPLOAD, waits for
window.__results[0], asserts zero /api requests and 173/173 golden symbol
parity via assert_golden, and prints the measured wall time.

Exits 0 only on a device with 0 /api requests and full golden parity, exits 2
printing DEVICE_PENDING when no Android device is attached (or with
--device-pending-ok, exits 0 instead).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.verify_browser import HOOK, UPLOAD, _raise_on_eval_error, assert_golden, assert_no_external_requests, http  # noqa: E402

ADB = "adb"
APP_ID = "com.zchord.offline"
APK = ROOT / "web/android/app/build/outputs/apk/debug/app-debug.apk"
GOLDEN = ROOT / "tests/fixtures/browser-golden.json"
PAGE_URL = "http://localhost/index.html"
CDP_PORT = 9222
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"


class DevicePending(Exception):
    """Raised when no Android device is attached."""


def device() -> str:
    try:
        out = subprocess.run(["adb", "get-state"], capture_output=True, text=True)
    except OSError as exc:
        raise DevicePending("no Android device attached") from exc
    if out.returncode or out.stdout.strip() != "device":
        raise DevicePending("no Android device attached")
    return out.stdout.strip()


def install_apk(adb: str = ADB, apk: Path = APK) -> None:
    if not apk.is_file():
        raise FileNotFoundError(f"APK not found at {apk}; run scripts/build_android.sh")
    subprocess.run([adb, "install", "-r", str(apk)], check=True, capture_output=True, text=True)


def start_app(adb: str = ADB) -> None:
    subprocess.run(
        [adb, "shell", "am", "start", "-n", f"{APP_ID}/{APP_ID}.MainActivity"],
        check=True,
        capture_output=True,
        text=True,
    )


async def find_webview_socket(adb: str = ADB, attempts: int = 10, delay: float = 1.0) -> str:
    """Find webview_devtools_remote_<pid> in adb shell 'cat /proc/net/unix'."""
    for _ in range(attempts):
        proc = subprocess.run([adb, "shell", "cat /proc/net/unix"], capture_output=True, text=True)
        match = re.search(r"@?(webview_devtools_remote_\d+)", proc.stdout)
        if match:
            return match.group(1)
        await asyncio.sleep(delay)
    raise RuntimeError("no webview_devtools_remote_* socket in /proc/net/unix; is the app running?")


def page_target(cdp_url: str = CDP_URL) -> dict:
    """Return the existing CDP page target (WebView may not support PUT /json/new)."""
    targets = http("GET", f"{cdp_url}/json/list") or []
    for target in targets:
        if target.get("type") == "page":
            return target
    raise RuntimeError("no CDP page target; is WebView debugging enabled?")


async def drive_webview(ws_url: str, golden: dict, page_url: str = PAGE_URL) -> tuple[dict, list[str], float, list[str]]:
    """Inject HOOK, navigate, run UPLOAD, wait for window.__results[0]."""
    import websockets

    calls = 0
    api_requests: list[str] = []
    all_requests: list[str] = []

    async with websockets.connect(ws_url, max_size=None) as ws:

        async def call(method: str, params: dict | None = None) -> dict:
            nonlocal calls
            calls += 1
            ident = calls
            await ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
            while True:
                message = json.loads(await ws.recv())
                if message.get("method") == "Network.requestWillBeSent":
                    url = message["params"]["request"]["url"]
                    all_requests.append(url)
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
        upload = await call("Runtime.evaluate", {"expression": UPLOAD, "awaitPromise": True})
        _raise_on_eval_error(upload, "upload test.wav")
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
    return result, api_requests, elapsed, all_requests


async def verify_android(adb: str = ADB) -> dict:
    """Drive the installed bundled app on the attached device and assert golden parity."""
    install_apk(adb)
    start_app(adb)
    socket_name = await find_webview_socket(adb)
    subprocess.run(
        [adb, "forward", f"tcp:{CDP_PORT}", f"localabstract:{socket_name}"],
        check=True,
        capture_output=True,
        text=True,
    )
    target = page_target()
    golden = json.loads(GOLDEN.read_text())["guitarset"]
    result, api_requests, elapsed, all_requests = await drive_webview(target["webSocketDebuggerUrl"], golden)
    print(f"analysis wall time: {elapsed:.1f}s")
    assert_golden(result, golden, api_requests)
    assert_no_external_requests(all_requests)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--device-pending-ok",
        action="store_true",
        help="exit 0 instead of 2 when no Android device is attached",
    )
    args = parser.parse_args(argv)
    try:
        device()
        asyncio.run(verify_android(ADB))
    except DevicePending as exc:
        print(f"DEVICE_PENDING: {exc}")
        return 0 if args.device_pending_ok else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

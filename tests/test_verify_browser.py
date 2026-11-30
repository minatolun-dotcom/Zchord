"""Tests for assert_golden in scripts/verify_browser.py."""

import pytest

from scripts.verify_browser import assert_golden

GOLDEN = {"symbols": ["C", "G"], "key": "C", "bpm": 120.0, "meter": "4/4"}
RESULT = {"symbols": ["C", "G"], "key": "C", "bpm": 120.0, "meter": "4/4"}


def test_assert_golden_prints_four_lines_and_passes(capsys):
    assert assert_golden(RESULT, GOLDEN, []) is None
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 4
    assert out[0] == "api requests: []"
    assert out[1] == "steps: 2 (golden 2)"
    assert out[2] == "symbols match golden: True"
    assert out[3] == "key / bpm / meter: C / 120.0 / 4/4"


def test_assert_golden_rejects_api_requests():
    with pytest.raises(AssertionError, match="made an /api request"):
        assert_golden(RESULT, GOLDEN, ["http://x/api/analyze"])


def test_assert_golden_rejects_symbol_mismatch():
    result = {**RESULT, "symbols": ["C", "F"]}
    with pytest.raises(AssertionError, match="symbol parity with golden failed"):
        assert_golden(result, GOLDEN, [])


def test_assert_no_external_requests_allows_localhost_and_data_and_blob():
    from scripts.verify_browser import assert_no_external_requests

    urls = [
        "http://localhost/index.html",
        "http://localhost:8900/assets/local.js",
        "https://localhost/models/learned.onnx",
        "http://127.0.0.1:8900/test.wav",
        "https://127.0.0.1/assets/app.js",
        "http://localhost/__vite_ping",
        "data:image/png;base64,AAAA",
        "blob:http://localhost/abcd-1234",
        "blob:null",
        "capacitor://localhost/index.html",
        "capacitor://localhost/assets/local.js",
        "ionic://localhost/",
    ]
    assert assert_no_external_requests(urls) is None


def test_assert_no_external_requests_rejects_external_urls():
    from scripts.verify_browser import assert_no_external_requests

    for url in [
        "http://example.com/x",
        "https://example.com/api/analyze",
        "http://localhost.evil.com/x",
        "http://127.0.0.1.evil.com/x",
        "http://10.0.0.1/x",
        "https://cdn.example.net/lib.js",
        "http://example.com/localhost",
    ]:
        with pytest.raises(AssertionError, match="external network request"):
            assert_no_external_requests([url])


def test_assert_no_external_requests_passes_empty_list():
    from scripts.verify_browser import assert_no_external_requests

    assert assert_no_external_requests([]) is None


def test_assert_golden_signature_unchanged_with_all_requests_helper_separate():
    # assert_golden still takes (result, golden, api_requests); assert_no_external_requests is separate.
    from scripts.verify_browser import assert_golden, assert_no_external_requests

    assert_golden(RESULT, GOLDEN, [])
    assert_no_external_requests(["http://localhost/index.html"])

"""Tests for scripts/verify_android.py."""

from types import SimpleNamespace

import pytest

from scripts.verify_android import DevicePending, device, main


def _fake_run(returncode: int, stdout: str = "", stderr: str = ""):
    def run(*args, **kwargs):
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)

    return run


def test_device_raises_pending_when_adb_fails(monkeypatch):
    monkeypatch.setattr("scripts.verify_android.subprocess.run", _fake_run(1, "", "no devices"))
    with pytest.raises(DevicePending):
        device()


def test_device_raises_pending_when_state_is_not_device(monkeypatch):
    monkeypatch.setattr("scripts.verify_android.subprocess.run", _fake_run(0, "offline\n"))
    with pytest.raises(DevicePending):
        device()


def test_device_returns_state_when_attached(monkeypatch):
    monkeypatch.setattr("scripts.verify_android.subprocess.run", _fake_run(0, "device\n"))
    assert device() == "device"


def test_main_prints_device_pending_and_exits_2(monkeypatch, capsys):
    def no_device():
        raise DevicePending("no Android device attached")

    monkeypatch.setattr("scripts.verify_android.device", no_device)
    assert main([]) == 2
    assert "DEVICE_PENDING" in capsys.readouterr().out


def test_main_device_pending_ok_exits_0(monkeypatch, capsys):
    def no_device():
        raise DevicePending("no Android device attached")

    monkeypatch.setattr("scripts.verify_android.device", no_device)
    assert main(["--device-pending-ok"]) == 0
    assert "DEVICE_PENDING" in capsys.readouterr().out


def test_device_raises_pending_when_adb_binary_missing(monkeypatch):
    def no_adb(*args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", "adb")

    monkeypatch.setattr("scripts.verify_android.subprocess.run", no_adb)
    with pytest.raises(DevicePending):
        device()


def test_main_prints_device_pending_and_exits_2_when_adb_missing(monkeypatch, capsys):
    def no_adb(*args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", "adb")

    monkeypatch.setattr("scripts.verify_android.subprocess.run", no_adb)
    assert main([]) == 2
    assert "DEVICE_PENDING" in capsys.readouterr().out

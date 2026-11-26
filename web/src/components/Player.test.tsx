import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Player from "./Player";

const audio = { currentTime: 0, volume: 0.5, paused: true };

beforeEach(() => {
  audio.paused = true;
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(function (this: HTMLMediaElement) {
    Object.defineProperty(this, "paused", { value: false, configurable: true });
    return Promise.resolve();
  });
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(function (this: HTMLMediaElement) {
    Object.defineProperty(this, "paused", { value: true, configurable: true });
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderPlayer() {
  const onTimeChange = vi.fn();
  const { container } = render(
    <Player songId={"a".repeat(32)} duration={180} onTimeChange={onTimeChange} />,
  );
  return { onTimeChange, audioEl: container.querySelector("audio") as HTMLAudioElement };
}

describe("Player keyboard control", () => {
  it("toggles playback with the space bar", () => {
    renderPlayer();
    fireEvent.keyDown(window, { key: " " });
    expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
    fireEvent.keyDown(window, { key: " " });
    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled();
  });

  it("seeks with left and right arrows and changes volume with up and down", () => {
    const { audioEl } = renderPlayer();
    audioEl.currentTime = 10;
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(audioEl.currentTime).toBe(20);
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(audioEl.currentTime).toBe(10);

    audioEl.volume = 0.5;
    fireEvent.keyDown(window, { key: "ArrowUp" });
    expect(audioEl.volume).toBeCloseTo(0.6);
    fireEvent.keyDown(window, { key: "ArrowDown" });
    expect(audioEl.volume).toBeCloseTo(0.5);
  });

  it("ignores shortcuts while typing in a field", () => {
    const { audioEl } = renderPlayer();
    const input = document.createElement("input");
    document.body.appendChild(input);
    input.focus();
    audioEl.currentTime = 10;
    fireEvent.keyDown(input, { key: "ArrowRight" });
    expect(audioEl.currentTime).toBe(10);
  });
});

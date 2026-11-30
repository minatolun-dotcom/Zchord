import "@testing-library/jest-dom/vitest";
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Waveform from "./Waveform";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Waveform", () => {
  it("moves the playhead with transform, not left", () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => [] }));
    const { container } = render(
      <Waveform songId={"a".repeat(32)} duration={10} currentTime={5} />,
    );
    const line = container.querySelector(".waveform-line") as HTMLElement;
    expect(line.style.transform).toContain("translate3d(50%");
    expect(line.style.left).toBe("");
  });
});

import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FretboardDiagram from "./FretboardDiagram";

const fetchMock = vi.hoisted(() => vi.fn());

function respondWith(voicing: (number | null)[]) {
  fetchMock.mockResolvedValue({ ok: true, json: async () => voicing });
}

async function renderedSvg() {
  const svg = screen.getByRole("img", { name: "Fretboard diagram for C" });
  await waitFor(() => expect(svg.querySelector(".fret-dot")).not.toBeNull());
  return svg;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

describe("FretboardDiagram", () => {
  it("draws every voicing fret inside the viewBox, with wires through fret 12", async () => {
    respondWith([0, 12, 0, 0, 0, 0]);
    const { container } = render(<FretboardDiagram chord="C" />);

    const svg = await renderedSvg();
    const width = Number(svg.getAttribute("viewBox")?.split(" ")[2] ?? 0);
    const dots = svg.querySelectorAll(".fret-dot");
    expect(dots).toHaveLength(1);

    const cx = Number(dots[0].getAttribute("cx"));
    expect(cx).toBeGreaterThan(0);
    expect(cx).toBeLessThan(width);
    expect(width).toBeGreaterThan(620);

    expect(svg.querySelectorAll(".fret-nut")).toHaveLength(1);
    expect(svg.querySelectorAll(".fret-wire")).toHaveLength(12);
    expect(svg.querySelectorAll(".fret-wire")[11]).toHaveAttribute("x1", "620");
    expect(svg.querySelectorAll(".fret-inlay")).toHaveLength(6);
    expect(container.querySelector("svg")).toHaveStyle({ maxWidth: "560px" });
  });

  it("keeps the compact diagram for low-position voicings", async () => {
    respondWith([3, 2, 0, 0, 0, 3]);
    render(<FretboardDiagram chord="C" />);

    const svg = await renderedSvg();
    expect(svg).toHaveAttribute("viewBox", "0 0 248 160");
    expect(svg.querySelectorAll(".fret-wire")).toHaveLength(4);
    expect(svg.querySelectorAll(".fret-inlay")).toHaveLength(1);
    expect(svg.querySelectorAll(".fret-dot")).toHaveLength(3);
  });
});

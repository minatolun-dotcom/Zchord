import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import LoadingBeat, { MUSIC_FACTS } from "./LoadingBeat";

afterEach(() => cleanup());

describe("LoadingBeat", () => {
  it("shows an animated beat and a real music fact", () => {
    render(<LoadingBeat />);
    expect(screen.getByTestId("loading-beat")).toBeInTheDocument();
    expect(MUSIC_FACTS.length).toBeGreaterThan(3);
    const shown = MUSIC_FACTS.some((fact) => screen.queryByText(fact) !== null);
    expect(shown).toBe(true);
  });
});

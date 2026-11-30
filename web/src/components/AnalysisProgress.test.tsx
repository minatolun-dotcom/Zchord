import "@testing-library/jest-dom/vitest";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AnalysisProgress from "./AnalysisProgress";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("AnalysisProgress", () => {
  it("uses a compositor-only scale for the fill", () => {
    const { container } = render(<AnalysisProgress progress={0.5} stage="Reading" />);
    const fill = container.querySelector(".analysis-progress-fill") as HTMLElement;
    expect(fill.style.transform).toContain("scaleX(0.5)");
    expect(fill.style.width).toBe("");
  });

  it("marks the active step from the stage label", () => {
    render(<AnalysisProgress progress={0.45} stage="Finding chords" />);
    const current = screen.getByRole("listitem", { current: "step" });
    expect(current).toHaveTextContent("Finding chords");
    expect(current).toHaveTextContent("Listening for chords and beats");
  });

  it("falls back to the first step for an unknown stage", () => {
    render(<AnalysisProgress progress={0.1} stage="mystery" />);
    const current = screen.getByRole("listitem", { current: "step" });
    expect(current).toHaveTextContent("Getting audio");
  });

  it("shows an elapsed still-working hint after five seconds", () => {
    vi.useFakeTimers();
    render(<AnalysisProgress progress={0.45} stage="Finding chords" />);
    act(() => vi.advanceTimersByTime(6000));
    expect(screen.getByText(/still working/i)).toBeInTheDocument();
    expect(screen.getByText(/6s/)).toBeInTheDocument();
  });
});

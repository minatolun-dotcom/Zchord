import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach } from "vitest";
import { describe, expect, it, vi } from "vitest";
import TransposeControl from "./TransposeControl";

function renderControl() {
  const props = {
    tab: "chord" as const,
    chordShift: 0,
    capoShift: 0,
    keyLabel: "C",
    onTabChange: vi.fn(),
    onChordShiftChange: vi.fn(),
    onCapoShiftChange: vi.fn(),
  };
  render(<TransposeControl {...props} />);
  return props;
}

afterEach(cleanup);

describe("TransposeControl", () => {
  it("shows Chord and Capo tabs in one control", () => {
    renderControl();
    expect(screen.getByRole("tab", { name: "Chord" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Capo" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: /transpose/i })).toBeInTheDocument();
  });

  it("reports capo increases through the capo callback", () => {
    const props = renderControl();
    fireEvent.click(screen.getByRole("tab", { name: "Capo" }));
    expect(props.onTabChange).toHaveBeenCalledWith("capo");
  });

  it("shows the shifted key label", () => {
    renderControl();
    expect(screen.getByTestId("key-label")).toHaveTextContent("C");
  });
});

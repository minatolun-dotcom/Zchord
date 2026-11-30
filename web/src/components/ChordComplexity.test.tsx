import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ChordComplexity, { mapComplexityToMode } from "./ChordComplexity";

afterEach(cleanup);

describe("ChordComplexity", () => {
  it("offers exactly Basic and Precise", () => {
    render(<ChordComplexity value="basic" onChange={vi.fn()} />);
    const group = screen.getByRole("group", { name: /chord complexity/i });
    expect(group.querySelectorAll("button")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Basic" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Precise" })).toHaveAttribute("aria-pressed", "false");
  });

  it("reports a change to Precise", () => {
    const onChange = vi.fn();
    render(<ChordComplexity value="basic" onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Precise" }));
    expect(onChange).toHaveBeenCalledWith("precise");
  });

  it("maps Basic to intermediate and Precise to advanced", () => {
    expect(mapComplexityToMode("basic")).toBe("intermediate");
    expect(mapComplexityToMode("precise")).toBe("advanced");
  });
});

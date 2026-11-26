import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import MatchStrength from "./MatchStrength";

afterEach(cleanup);

describe("MatchStrength", () => {
  it("labels a bounded score as match strength, never a probability", () => {
    render(<MatchStrength value={0.83} />);
    const badge = screen.getByTestId("match-strength");

    expect(badge).toHaveTextContent("Match strength");
    expect(badge).toHaveTextContent("0.83");
    expect(badge).not.toHaveTextContent("%");
    expect(badge).not.toHaveTextContent(/probability|confidence/i);
  });

  it("does not invent a score when none was stored", () => {
    render(<MatchStrength value={undefined} />);
    expect(screen.getByTestId("match-strength")).toHaveTextContent("—");

    render(<MatchStrength value={1.4} />);
    expect(screen.getAllByTestId("match-strength")[1]).toHaveTextContent("—");
  });
});

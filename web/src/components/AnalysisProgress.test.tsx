import "@testing-library/jest-dom/vitest";
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import AnalysisProgress from "./AnalysisProgress";

afterEach(cleanup);

describe("AnalysisProgress", () => {
  it("uses a compositor-only scale for the fill", () => {
    const { container } = render(<AnalysisProgress progress={0.5} stage="Reading" />);
    const fill = container.querySelector(".analysis-progress-fill") as HTMLElement;
    expect(fill.style.transform).toContain("scaleX(0.5)");
    expect(fill.style.width).toBe("");
  });
});

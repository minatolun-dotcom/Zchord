import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import KeyBadge from "./KeyBadge";

afterEach(cleanup);

describe("KeyBadge", () => {
  it("shows the detected key as read-only text, not a control", () => {
    render(<KeyBadge keyName="Am" />);

    expect(screen.getByTestId("detected-key")).toHaveTextContent("Detected key");
    expect(screen.getByTestId("detected-key")).toHaveTextContent("Am");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("is honest when no key was detected", () => {
    render(<KeyBadge keyName={null} />);

    expect(screen.getByTestId("detected-key")).toHaveTextContent("Detected key");
    expect(screen.getByTestId("detected-key")).toHaveTextContent("—");
  });

  it("shows a confident detected meter as a read-only chip", () => {
    render(<KeyBadge keyName="C" meter={{ signature: "4/4", confidence: 0.8, bar_times: [0, 2] }} />);

    expect(screen.getByTestId("detected-meter")).toHaveTextContent("4/4");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("hides a low-confidence meter chip", () => {
    render(<KeyBadge keyName="C" meter={{ signature: "6/8", confidence: 0.2, bar_times: [0] }} />);

    expect(screen.queryByTestId("detected-meter")).not.toBeInTheDocument();
  });
});

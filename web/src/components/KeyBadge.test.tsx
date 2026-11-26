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
});

import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import LoadingBeat, { MUSIC_FACTS, MusicQuote } from "./LoadingBeat";

afterEach(() => cleanup());

describe("LoadingBeat", () => {
  it("shows only the animated beat, not the quote", () => {
    render(<LoadingBeat />);
    expect(screen.getByTestId("loading-beat")).toBeInTheDocument();
    expect(MUSIC_FACTS.every((fact) => screen.queryByText(fact) === null)).toBe(true);
  });
});

describe("MusicQuote", () => {
  it("shows a quoted fact in an italic serif style", () => {
    const quote = render(<MusicQuote />).container.querySelector(".music-quote") as HTMLElement;
    expect(quote).not.toBeNull();
    expect(quote.textContent?.startsWith("“")).toBe(true);
    expect(quote.textContent?.endsWith("”")).toBe(true);
    expect(MUSIC_FACTS.some((fact) => quote.textContent?.includes(fact))).toBe(true);
  });
});

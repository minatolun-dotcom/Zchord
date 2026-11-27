import { describe, expect, it } from "vitest";
import { romanFor } from "./romanNumerals";

describe("romanFor", () => {
  it("maps a chord to its scale degree numeral in the detected key", () => {
    expect(romanFor("C", "C")).toBe("I");
    expect(romanFor("Am", "C")).toBe("vi");
  });

  it("returns the stored chord when key evidence is missing", () => {
    expect(romanFor("Bm", null)).toBe("Bm");
  });
});

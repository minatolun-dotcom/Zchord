import { describe, expect, it } from "vitest";
import cases from "../../tests/fixtures/simplify_cases.json";
import { simplifySymbol } from "./simplify";

describe("simplifySymbol", () => {
  it.each(cases)("maps %s to %s", (raw, expected) => {
    expect(simplifySymbol(raw)).toBe(expected);
  });
});

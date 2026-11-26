import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";

function jsonResponse(body: unknown, status = 400): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("api error details", () => {
  it("uses a string detail from the error response", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ detail: "Bad song id" }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.getSong("bad")).rejects.toMatchObject({
      message: "Bad song id",
      status: 400,
    });
  });

  it("serializes an object detail instead of showing [object Object]", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ detail: { msg: "invalid", fields: ["url"] } }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.getSong("bad")).rejects.toMatchObject({
      message: '{"msg":"invalid","fields":["url"]}',
      status: 400,
    });
  });

  it("falls back to the status when the error body is not JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("<html>", { status: 502 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.getSong("bad")).rejects.toMatchObject({
      message: "Request failed (502).",
      status: 502,
    });
  });
});

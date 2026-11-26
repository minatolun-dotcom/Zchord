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

describe("admin client", () => {
  it("reads the four read-only admin endpoints", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ status: "ok" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await api.getAdminDatasets();
    await api.getAdminMetrics();
    await api.getAdminErrors();
    await api.getAdminCompare("Track01");

    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      "/api/admin/datasets",
      "/api/admin/metrics",
      "/api/admin/errors",
      "/api/admin/compare/Track01",
    ]);
    expect(fetchMock.mock.calls.every(([, options]) => options === undefined)).toBe(true);
  });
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

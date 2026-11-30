import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FEATURE, assetBaseUrl, assetUrl, loadMel, loadWindow } from "./features";

const sampleRate = 16000;
const nFft = 2048;
const hop = 256;
const nMels = 128;
const groups = 16;
const groupHop = 8;

const assets = resolve(process.cwd(), "public/models");

afterEach(() => vi.unstubAllGlobals());

describe("browser feature constants", () => {
  it("matches the trained model config", () => {
    expect(FEATURE).toMatchObject({
      sampleRate,
      nFft,
      hopLength: hop,
      nMels,
      fmin: 0,
      fmax: 11025,
      eps: 1.0,
      // server/learned_features.py: round(16000 / 256) = 62 (banker's rounding)
      localMeanRadius: 62,
      groupFrames: groups,
      groupHop: groupHop,
      classes: 109,
    });
  });

  it("loads mel and window assets with the expected sizes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const name = url.split("/").pop() ?? "";
        const bytes = readFileSync(resolve(assets, name));
        return {
          ok: true,
          arrayBuffer: async () =>
            bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
        };
      }),
    );
    const base = assetBaseUrl();
    const mel = await loadMel(base);
    const window = await loadWindow(base);
    expect(mel.length).toBe(nMels * (nFft / 2 + 1));
    expect(window.length).toBe(nFft);
  });

  it("resolves assets under the Capacitor local scheme", () => {
    const documentBase = "http://localhost/index.html";
    vi.stubGlobal("document", { baseURI: documentBase });
    const base = assetBaseUrl();
    // Vitest exposes BASE_URL as "/" (the Vite build uses "./"); assert the
    // resolved URL from the actual base, and pin it to the site root either way.
    expect(base).toBe(new URL(import.meta.env.BASE_URL || "./", documentBase).toString());
    expect(new URL(base).pathname).toBe("/");
    expect(assetUrl("models/mel.bin", base)).toBe("http://localhost/models/mel.bin");
  });
});

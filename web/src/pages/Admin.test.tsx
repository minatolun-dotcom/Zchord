import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  AdminCompare,
  AdminDataset,
  AdminErrors,
  AdminMetrics,
  SongResponse,
} from "../types";
import App from "../App";
import SongPage from "./SongPage";
import Admin from "./Admin";

const mocks = vi.hoisted(() => ({
  getSong: vi.fn(),
  getAdminDatasets: vi.fn(),
  getAdminMetrics: vi.fn(),
  getAdminErrors: vi.fn(),
  getAdminCompare: vi.fn(),
}));

vi.mock("../api", () => ({
  api: {
    getSong: mocks.getSong,
    getAdminDatasets: mocks.getAdminDatasets,
    getAdminMetrics: mocks.getAdminMetrics,
    getAdminErrors: mocks.getAdminErrors,
    getAdminCompare: mocks.getAdminCompare,
  },
}));

const datasets: AdminDataset[] = [
  {
    name: "guitarset",
    license: "CC BY 4.0",
    commercial_ok: true,
    audio_available: true,
    status: "ok",
    reason: null,
    citation: "Xi et al., GuitarSet, ISMIR 2018.",
    source_url: "https://github.com/ucdavisplmlab/guitarset",
  },
  {
    name: "billboard",
    license: "CC0",
    commercial_ok: true,
    audio_available: false,
    status: "annotation_only",
    reason: "annotations only; matching legally held audio must be supplied by the user",
    citation: "Burgoyne et al., ISMIR 2011.",
    source_url: "https://ddmal.ca/research/",
  },
  {
    name: "casd",
    license: "CC BY-NC-SA 4.0",
    commercial_ok: false,
    audio_available: false,
    status: "blocked",
    reason: "CC BY-NC-SA 4.0 is non-commercial and share-alike; not permitted for commercial or shipped use",
    citation: "Koops et al., JNMR 48(3).",
    source_url: "https://github.com/chordify/CASD",
  },
];

function metric(
  median: number | null,
  minimum: number | null,
  perAnnotator: number[],
  blocked = false,
  reason: string | null = null,
) {
  return { median, min: minimum, per_annotator: perAnnotator, blocked, reason };
}

const metrics: AdminMetrics = {
  status: "ok",
  reason: null,
  source: "data/benchmark-report.md",
  engines: ["legacy", "nnls_v2"],
  modes: ["intermediate"],
  metrics: {
    legacy: {
      intermediate: {
        status: "ok",
        tracks: 5,
        values: {
          root_accuracy: metric(0.62, 0.55, [0.62, 0.55]),
          inversion_accuracy: metric(null, null, [], true, "no bass annotations"),
        },
      },
    },
    nnls_v2: {
      intermediate: {
        status: "ok",
        tracks: 5,
        values: {
          root_accuracy: metric(0.81, 0.74, [0.81, 0.74]),
          inversion_accuracy: metric(null, null, [], true, "no bass annotations"),
        },
      },
    },
  },
};

const errors: AdminErrors = {
  status: "ok",
  reason: null,
  source: "data/benchmark-report.md",
  buckets: ["wrong_root", "key"],
  counts: {
    legacy: { intermediate: { wrong_root: 12, key: null } },
    nnls_v2: { intermediate: { wrong_root: 5, key: null } },
  },
};

const compare: AdminCompare = {
  track_id: "Track01",
  status: "ok",
  reason: null,
  annotations: [
    {
      track_id: "Track01",
      source_path: "data/guitarset/annotations/Track01.jams",
      annotator_id: "alice",
      source_format: "jams",
      original_label: "C:maj | G:maj",
      normalized: "C | G",
      segments: [],
      metadata: {},
      license: "CC BY 4.0",
    },
    {
      track_id: "Track01",
      source_path: "data/guitarset/annotations/Track01.lab",
      annotator_id: "bob",
      source_format: "lab",
      original_label: "C | Am",
      normalized: "C | Am",
      segments: [],
      metadata: {},
      license: "CC BY 4.0",
    },
  ],
  engines: {
    legacy: {
      status: "ok",
      reason: null,
      engine: "legacy",
      engine_version: "1",
      segments: [],
      key: "C",
      timeline: [
        {
          annotator_id: "alice",
          frames: [
            { start: 0, end: 2, predicted: "C", annotated: "C" },
            { start: 2, end: 4, predicted: "G", annotated: "G" },
          ],
        },
      ],
      metrics: null,
      errors: {},
    },
    nnls_v2: {
      status: "ok",
      reason: null,
      engine: "nnls_v2",
      engine_version: "2",
      segments: [],
      key: "C",
      timeline: [
        {
          annotator_id: "alice",
          frames: [{ start: 0, end: 2, predicted: "C", annotated: "C" }],
        },
        {
          annotator_id: "bob",
          frames: [{ start: 2, end: 4, predicted: "G", annotated: "Am" }],
        },
      ],
      metrics: null,
      errors: {},
    },
  },
};

const blockedMetricsPayload: AdminMetrics = {
  ...metrics,
  status: "blocked",
  reason: "no paired GuitarSet audio for this run",
  metrics: {
    legacy: {
      intermediate: {
        status: "blocked",
        tracks: 5,
        values: {
          // Deliberately populated: a blocked payload must not render these.
          root_accuracy: metric(0.99, 0.88, [0.99, 0.88]),
        },
      },
    },
  },
};

const distributionCompare: AdminCompare = {
  ...compare,
  engines: {
    legacy: {
      ...compare.engines.legacy,
      metrics: {
        root_accuracy: 0.84,
        per_annotator: [{ root_accuracy: 0.91 }, { root_accuracy: 0.77 }],
        blocked: [],
        annotator_ids: ["alice", "bob"],
        spread: { root_accuracy: { min: 0.77, max: 0.91 } },
        blocked_reasons: {},
      },
    },
    nnls_v2: {
      ...compare.engines.nnls_v2,
      status: "blocked",
      reason: "no cached analysis for this track",
      timeline: [],
    },
  },
};

function renderAdmin() {
  return render(
    <MemoryRouter>
      <Admin />
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

beforeEach(() => {
  mocks.getAdminDatasets.mockResolvedValue(datasets);
  mocks.getAdminMetrics.mockResolvedValue(metrics);
  mocks.getAdminErrors.mockResolvedValue(errors);
  mocks.getAdminCompare.mockResolvedValue(compare);
  mocks.getSong.mockResolvedValue({
    meta: {
      id: "beginner-fixture",
      title: "Beginner fixture",
      source: "upload",
      status: "ready",
      error: null,
      duration: 180,
    },
    analysis: {
      segments: [{ start: 0, end: 2, chord: "C", confidence: 0.9 }],
      instrument: "guitar",
      model: "baseline",
    },
    status: "ready",
  } satisfies SongResponse);
});

describe("Admin dashboard", () => {
  it("shows license status and a song timeline comparison", async () => {
    renderAdmin();
    expect(await screen.findByText(/casd/i)).toBeInTheDocument();
    expect(screen.getByRole("table", { name: /timeline comparison/i })).toBeInTheDocument();
  });

  it("wires /admin to the dashboard route", async () => {
    window.history.pushState({}, "", "/admin");
    try {
      render(<App />);
      expect(
        await screen.findByRole("heading", { name: /engine comparison/i }),
      ).toBeInTheDocument();
    } finally {
      window.history.pushState({}, "", "/");
    }
  });

  it("keeps the current chord visible for a beginner in the first viewport", async () => {
    render(
      <MemoryRouter initialEntries={["/song/beginner-fixture"]}>
        <SongPage />
      </MemoryRouter>,
    );
    const label = await screen.findByRole("button", { name: /^Change chord/ });
    expect(label).toBeVisible();
    expect(label).toHaveTextContent(/^[A-G]/);
  });

  it("reports dataset licenses without treating blocked corpora as usable", async () => {
    renderAdmin();
    const table = await screen.findByRole("table", { name: /datasets and licenses/i });
    const casdRow = within(table).getByRole("row", { name: /casd/i });
    expect(casdRow).toHaveTextContent(/blocked/i);
    expect(casdRow).toHaveTextContent(/non-commercial and share-alike/i);
    expect(within(table).getByRole("row", { name: /guitarset/i })).toHaveTextContent(/ready/i);
  });

  it("compares engines with per-annotator spread and keeps blocked metrics blocked", async () => {
    renderAdmin();
    const table = await screen.findByRole("table", { name: /model comparison/i });
    expect(table).toHaveTextContent(/nnls_v2/i);
    expect(table).toHaveTextContent(/0\.81/);
    expect(table).toHaveTextContent(/0\.74/);
    expect(table).toHaveTextContent(/0\.62/);
    const blocked = within(table).getAllByText(/no bass annotations/i);
    expect(blocked.length).toBeGreaterThan(0);
    expect(table).not.toHaveTextContent(/blocked 0\b/);
  });

  it("shows error buckets as blocked with a reason instead of zeros", async () => {
    mocks.getAdminErrors.mockResolvedValue({
      ...errors,
      status: "blocked",
      reason: "no benchmark report available",
      counts: { legacy: { intermediate: { wrong_root: null, key: null } } },
    });
    renderAdmin();
    const table = await screen.findByRole("table", { name: /error buckets/i });
    expect(table).toHaveTextContent(/no benchmark report available/i);
    expect(table).toHaveTextContent(/blocked/i);
    expect(table).not.toHaveTextContent(/\b0\b/);
  });

  it("says genre is unavailable when no dataset supplies genre metadata", async () => {
    renderAdmin();
    expect(await screen.findByText(/genre unavailable/i)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: /genre/i })).not.toBeInTheDocument();
  });

  it("loads a song timeline comparison with every annotation separately", async () => {
    renderAdmin();
    fireEvent.change(screen.getByLabelText(/track id/i), { target: { value: "Track01" } });
    fireEvent.click(screen.getByRole("button", { name: /compare track/i }));
    const table = await screen.findByRole("table", { name: /timeline comparison/i });
    expect((await within(table).findAllByText(/alice/)).length).toBeGreaterThan(0);
    expect(table).toHaveTextContent(/bob/);
    expect(table).toHaveTextContent(/Am/);
    expect(mocks.getAdminCompare).toHaveBeenCalledWith("Track01");
  });

  it("never renders numbers from a top-level blocked metrics payload", async () => {
    mocks.getAdminMetrics.mockResolvedValue(blockedMetricsPayload);
    renderAdmin();
    expect(await screen.findByText(/no paired GuitarSet audio for this run/i)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: /model comparison/i })).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/0\.99/);
    expect(document.body).not.toHaveTextContent(/0\.88/);
  });

  it("shows per-annotator distribution and a blocked compare engine", async () => {
    mocks.getAdminCompare.mockResolvedValue(distributionCompare);
    renderAdmin();
    fireEvent.change(screen.getByLabelText(/track id/i), { target: { value: "Track01" } });
    fireEvent.click(screen.getByRole("button", { name: /compare track/i }));

    const distribution = await screen.findByText(/root accuracy per annotator/i);
    expect(distribution).toHaveTextContent(/0\.91 · 0\.77/);
    expect(distribution).toHaveTextContent(/median: 0\.84/);
    expect(distribution).toHaveTextContent(/min: 0\.77/);

    const table = screen.getByRole("table", { name: /timeline comparison/i });
    expect(table).toHaveTextContent(/no cached analysis for this track/i);
    expect(within(table).queryByText(/predicted: C/i)).not.toBeInTheDocument();
  });

  it("shows a blocked comparison reason without inventing predictions", async () => {
    mocks.getAdminCompare.mockResolvedValue({
      track_id: "Track01",
      status: "blocked",
      reason: "nnls_v2: no cached analysis for this track",
      annotations: [],
      engines: {},
    } satisfies AdminCompare);
    renderAdmin();
    fireEvent.change(screen.getByLabelText(/track id/i), { target: { value: "Track01" } });
    fireEvent.click(screen.getByRole("button", { name: /compare track/i }));
    expect(await screen.findByText(/no cached analysis for this track/i)).toBeInTheDocument();
    const table = screen.getByRole("table", { name: /timeline comparison/i });
    expect(within(table).queryByText(/predicted: C/i)).not.toBeInTheDocument();
  });
});

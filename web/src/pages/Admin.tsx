import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import SiteHeader from "../components/SiteHeader";
import type { AdminCompare, AdminDataset, AdminMetricValue } from "../types";

const METRIC_LABELS: Record<string, string> = {
  root_accuracy: "Root accuracy",
  quality_accuracy: "Quality accuracy",
  major_minor_accuracy: "Major / minor accuracy",
  inversion_accuracy: "Inversion accuracy",
  wcsr: "Weighted chord-symbol recall",
  transition_precision: "Transition precision",
  transition_recall: "Transition recall",
  false_changes_per_minute: "False changes / minute",
  timestamp_median_ms: "Timestamp median (ms)",
  timestamp_p90_ms: "Timestamp p90 (ms)",
  key_accuracy: "Key accuracy",
  raw_vocabulary_accuracy: "Raw vocabulary accuracy",
};

const STATUS_LABELS: Record<string, string> = {
  ok: "Ready",
  blocked: "Blocked",
  annotation_only: "Annotation only",
};

interface Resource<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

const loadDatasets = () => api.getAdminDatasets();
const loadMetrics = () => api.getAdminMetrics();
const loadErrors = () => api.getAdminErrors();

function messageOf(error: unknown, fallback: string): string {
  const detail = error instanceof Error && error.message ? error.message : fallback;
  return `${detail} Check that the local server is running, then refresh.`;
}

function useResource<T>(load: () => Promise<T>): Resource<T> {
  const [state, setState] = useState<Resource<T>>({
    data: null,
    loading: true,
    error: null,
  });
  useEffect(() => {
    let active = true;
    load()
      .then((data) => {
        if (active) setState({ data, loading: false, error: null });
      })
      .catch((cause: unknown) => {
        if (active) {
          setState({ data: null, loading: false, error: messageOf(cause, "View unavailable.") });
        }
      });
    return () => {
      active = false;
    };
  }, [load]);
  return state;
}

function formatNumber(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

function timeLabel(seconds: number): string {
  return `${seconds.toFixed(1)}s`;
}

function StatusPill({ status }: { status: string }) {
  const variant = status === "ok" || status === "blocked" ? status : "quiet";
  return (
    <span
      className={`admin-status${variant === "quiet" ? "" : ` admin-status--${variant}`}`}
    >
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

function Blocked({ reason }: { reason: string | null }) {
  return (
    <span className="admin-blocked">
      Blocked
      <span className="admin-blocked-reason">
        {reason ?? "measurement absent from the stored report"}
      </span>
    </span>
  );
}

function Section({
  title,
  intro,
  children,
}: {
  title: string;
  intro: string;
  children: ReactNode;
}) {
  return (
    <section className="admin-section">
      <h2>{title}</h2>
      <p>{intro}</p>
      {children}
    </section>
  );
}

function LoadingNote({ children }: { children: ReactNode }) {
  return (
    <p className="pending-note" role="status">
      {children}
    </p>
  );
}

function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p className="error-note" role="alert">
      {children}
    </p>
  );
}

function DatasetSection() {
  const { data, loading, error } = useResource(loadDatasets);
  return (
    <Section
      title="Datasets and licenses"
      intro="License facts gate use; they never enable a blocked corpus. Citation and source are kept beside each verdict."
    >
      {loading && <LoadingNote>Loading dataset registry…</LoadingNote>}
      {error && <ErrorNote>Could not load datasets. {error}</ErrorNote>}
      {data && (
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label="Datasets and licenses">
            <thead>
              <tr>
                <th scope="col">Dataset</th>
                <th scope="col">License</th>
                <th scope="col">Use status</th>
                <th scope="col">Audio</th>
                <th scope="col">Reason and provenance</th>
              </tr>
            </thead>
            <tbody>
              {data.map((dataset: AdminDataset) => (
                <tr key={dataset.name}>
                  <th scope="row">{dataset.name}</th>
                  <td>{dataset.license}</td>
                  <td>
                    <StatusPill status={dataset.status} />
                  </td>
                  <td>{dataset.audio_available ? "Available" : "Withheld"}</td>
                  <td>
                    <div className="admin-cell-stack">
                      {dataset.reason && (
                        <span className="admin-blocked-reason">{dataset.reason}</span>
                      )}
                      <span className="admin-source">
                        {dataset.citation} ·{" "}
                        <a href={dataset.source_url} rel="noreferrer">
                          Source
                        </a>
                      </span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function metricRow(
  engine: string,
  mode: string,
  name: string,
  value: AdminMetricValue,
): ReactNode {
  return (
    <tr key={`${engine}-${mode}-${name}`}>
      <th scope="row">{engine}</th>
      <td className="mono">{mode}</td>
      <td>{METRIC_LABELS[name] ?? name}</td>
      <td className="mono">{formatNumber(value.median)}</td>
      <td className="mono">{formatNumber(value.min)}</td>
      <td className="mono">
        {value.per_annotator.length
          ? value.per_annotator.map(formatNumber).join(" · ")
          : "—"}
      </td>
      <td>{value.blocked ? <Blocked reason={value.reason} /> : "Measured"}</td>
    </tr>
  );
}

function MetricsSection() {
  const { data, loading, error } = useResource(loadMetrics);
  const rows: ReactNode[] = [];
  // A blocked run never renders stored numbers, even if the payload contains
  // populated cells: those cells are not measurements.
  if (data && data.status !== "blocked") {
    const engines = data.engines.length ? data.engines : Object.keys(data.metrics);
    for (const engine of engines) {
      const byMode = data.metrics[engine] ?? {};
      const modes = data.modes.length ? data.modes : Object.keys(byMode);
      for (const mode of modes) {
        const section = byMode[mode];
        if (!section) continue;
        for (const [name, value] of Object.entries(section.values)) {
          rows.push(metricRow(engine, mode, name, value));
        }
      }
    }
  }
  return (
    <Section
      title="Model comparison"
      intro="Each human annotation is scored separately. Median and minimum are summaries of that distribution, not a single truth."
    >
      {loading && <LoadingNote>Loading accuracy report…</LoadingNote>}
      {error && <ErrorNote>Could not load metrics. {error}</ErrorNote>}
      {data?.status === "blocked" && (
        <ErrorNote>
          Blocked — {data.reason ?? "no scored benchmark report"}. No accuracy numbers were
          fabricated.
        </ErrorNote>
      )}
      {data && data.status !== "blocked" && rows.length > 0 && (
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label="Model comparison">
            <thead>
              <tr>
                <th scope="col">Engine</th>
                <th scope="col">Mode</th>
                <th scope="col">Metric</th>
                <th scope="col">Median</th>
                <th scope="col">Min</th>
                <th scope="col">Per annotator</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
        </div>
      )}
      {data && data.status !== "blocked" && rows.length === 0 && (
        <p className="empty-note">No metric tables are stored in the benchmark report.</p>
      )}
    </Section>
  );
}

function ErrorsSection() {
  const { data, loading, error } = useResource(loadErrors);
  const buckets = data
    ? data.buckets.length
      ? data.buckets
      : [
          ...new Set(
            Object.values(data.counts).flatMap((modes) =>
              Object.values(modes).flatMap((counts) => Object.keys(counts)),
            ),
          ),
        ]
    : [];
  const rows: ReactNode[] = [];
  if (data) {
    for (const [engine, modes] of Object.entries(data.counts)) {
      for (const [mode, counts] of Object.entries(modes)) {
        rows.push(
          <tr key={`${engine}-${mode}`}>
            <th scope="row">{engine}</th>
            <td className="mono">{mode}</td>
            {buckets.map((bucket) => {
              const count = counts[bucket];
              const blocked = data.status === "blocked" || count == null;
              return (
                <td className="mono" key={bucket}>
                  {blocked ? (
                    <Blocked reason={data.reason ?? "not measured in this report"} />
                  ) : (
                    formatNumber(count)
                  )}
                </td>
              );
            })}
          </tr>,
        );
      }
    }
  }
  return (
    <Section
      title="Error buckets"
      intro="Counts come from the same scored run as the accuracy table. A blocked bucket keeps its reason instead of a zero."
    >
      {loading && <LoadingNote>Loading error analysis…</LoadingNote>}
      {error && <ErrorNote>Could not load error buckets. {error}</ErrorNote>}
      {data && rows.length > 0 && (
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label="Error buckets">
            <thead>
              <tr>
                <th scope="col">Engine</th>
                <th scope="col">Mode</th>
                {buckets.map((bucket) => (
                  <th scope="col" key={bucket}>
                    {bucket.replace(/_/g, " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
        </div>
      )}
      {data && rows.length === 0 && (
        <p className="empty-note">No error buckets are stored in the benchmark report.</p>
      )}
    </Section>
  );
}

function GenreSection() {
  return (
    <Section
      title="Genre breakdown"
      intro="A breakdown is shown only where an installed dataset records genre per track."
    >
      <p className="empty-note">
        Genre unavailable — no dataset in v1 records genre metadata, so no breakdown is
        inferred.
      </p>
    </Section>
  );
}

function CompareSection() {
  const [trackId, setTrackId] = useState("");
  const [result, setResult] = useState<AdminCompare | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const id = trackId.trim();
    if (!id) {
      setResult(null);
      setError("Enter a track id to compare.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      setResult(await api.getAdminCompare(id));
    } catch (cause) {
      setResult(null);
      setError(messageOf(cause, "That track could not be compared."));
    } finally {
      setLoading(false);
    }
  }

  const engines = result?.engines ?? {};
  const engineNames = Object.keys(engines);
  const timelineRows: ReactNode[] = [];
  for (const [name, engine] of Object.entries(engines)) {
    const label = `${engine.engine} v${engine.engine_version}`;
    if (engine.status !== "ok") {
      timelineRows.push(
        <tr key={name}>
          <th scope="row">{label}</th>
          <td colSpan={4}>
            <Blocked reason={engine.reason} />
          </td>
        </tr>,
      );
      continue;
    }
    if (!engine.timeline.length) {
      timelineRows.push(
        <tr key={name}>
          <th scope="row">{label}</th>
          <td colSpan={4}>No cached timeline for this track.</td>
        </tr>,
      );
      continue;
    }
    for (const [annotatorIndex, annotator] of engine.timeline.entries()) {
      for (const [index, frame] of annotator.frames.entries()) {
        timelineRows.push(
          <tr key={`${name}-${annotatorIndex}-${index}`}>
            <th scope="row">{label}</th>
            <td>{annotator.annotator_id}</td>
            <td className="mono">
              {timeLabel(frame.start)}–{timeLabel(frame.end)}
            </td>
            <td className="mono">{frame.predicted ?? "—"}</td>
            <td className="mono">{frame.annotated ?? "—"}</td>
          </tr>,
        );
      }
    }
  }

  return (
    <Section
      title="Song timeline comparison"
      intro="Predictions are shown against every human annotation separately. Original labels are preserved; disagreement is left visible."
    >
      <form className="admin-form" onSubmit={compare}>
        <div className="admin-field">
          <label htmlFor="admin-track">Track id</label>
          <input
            id="admin-track"
            value={trackId}
            onChange={(event) => setTrackId(event.target.value)}
            placeholder="e.g. Track01"
          />
        </div>
        <button className="button-primary button-small" type="submit" disabled={loading}>
          {loading ? "Comparing…" : "Compare track"}
        </button>
      </form>
      {error && <ErrorNote>{error}</ErrorNote>}
      {result?.status === "blocked" && result.reason && (
        <ErrorNote>Blocked — {result.reason} No predictions were invented.</ErrorNote>
      )}
      {result && result.annotations.length > 0 && (
        <div className="admin-annotations">
          <h3>Annotations</h3>
          <ul>
            {result.annotations.map((annotation) => (
              <li key={`${annotation.source_path}-${annotation.annotator_id}`}>
                <strong>{annotation.annotator_id}</strong> · {annotation.source_format} ·
                original: <span className="mono">{annotation.original_label}</span> ·{" "}
                {annotation.license}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="admin-table-wrap">
        <table className="admin-table" aria-label="Timeline comparison">
          <thead>
            <tr>
              <th scope="col">Engine version</th>
              <th scope="col">Annotator</th>
              <th scope="col">Window</th>
              <th scope="col">Predicted</th>
              <th scope="col">Annotated</th>
            </tr>
          </thead>
          <tbody>
            {timelineRows.length ? (
              timelineRows
            ) : (
              <tr>
                <td colSpan={5}>
                  {result
                    ? "No timeline is available for this track in the stored data."
                    : "Enter a track id and choose Compare track to see predictions against each annotation."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {engineNames.map((name) => {
        const engine = engines[name];
        const report = engine.metrics;
        if (!report) return null;
        const blocked = report.blocked.includes("root_accuracy");
        const values = report.per_annotator
          .map((row) => row.root_accuracy)
          .filter((value): value is number => typeof value === "number");
        return (
          <p className="admin-note" key={name}>
            <strong>{engine.engine} v{engine.engine_version}</strong> · root accuracy per
            annotator: {values.length ? values.map(formatNumber).join(" · ") : "—"} ·
            median: {blocked ? "Blocked" : formatNumber(report.root_accuracy)} · min:{" "}
            {blocked ? (
              <Blocked reason={report.blocked_reasons.root_accuracy ?? null} />
            ) : (
              formatNumber(report.spread.root_accuracy?.min)
            )}
          </p>
        );
      })}
    </Section>
  );
}

export default function Admin() {
  return (
    <div className="app-shell app-shell--admin">
      <SiteHeader />
      <main className="admin-page">
        <div className="admin-topbar">
          <div>
            <h1>Engine comparison</h1>
            <p>
              Local benchmark readout. This view is read-only: it does not train, analyse,
              download or change data.
            </p>
          </div>
          <span className="admin-readonly">Localhost only · no auth in v1</span>
        </div>
        <div className="admin-content">
          <DatasetSection />
          <MetricsSection />
          <ErrorsSection />
          <GenreSection />
          <CompareSection />
        </div>
        <p className="admin-note">
          <Link to="/">Back to start</Link>
        </p>
      </main>
    </div>
  );
}

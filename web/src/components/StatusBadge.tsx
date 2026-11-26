import type { Status } from "../types";

const LABELS: Record<Status, string> = {
  queued: "In queue",
  processing: "Analyzing",
  ready: "Ready",
  failed: "Failed",
};

export default function StatusBadge({ status }: { status: Status }) {
  return (
    <span className={`status-badge status-badge--${status}`}>
      <span className="status-dot" aria-hidden="true" />
      {LABELS[status] ?? status}
    </span>
  );
}

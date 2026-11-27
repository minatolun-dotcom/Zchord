import type { MeterInfo } from "../types";

/** Read-only key detected from the recording; independent of the Transpose control. */
export default function KeyBadge({ keyName, meter }: { keyName?: string | null; meter?: MeterInfo | null }) {
  const value = keyName?.trim() ? keyName : "—";
  const signature = meter?.signature?.trim() ? meter.signature : null;
  return (
    <span
      className="key-badge"
      data-testid="detected-key"
      title="Detected from the recording; Transpose does not change it."
    >
      <span className="key-label">Detected key</span>
      <strong className="mono">{value}</strong>
      {signature ? <span className="key-meter mono" data-testid="detected-meter">{signature}</span> : null}
    </span>
  );
}

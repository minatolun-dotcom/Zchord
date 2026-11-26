/** Read-only key detected from the recording; independent of the Transpose control. */
export default function KeyBadge({ keyName }: { keyName?: string | null }) {
  const value = keyName?.trim() ? keyName : "—";
  return (
    <span
      className="key-badge"
      data-testid="detected-key"
      title="Detected from the recording; Transpose does not change it."
    >
      <span className="key-label">Detected key</span>
      <strong className="mono">{value}</strong>
    </span>
  );
}

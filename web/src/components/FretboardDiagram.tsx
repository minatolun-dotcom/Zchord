import { useEffect, useState } from "react";

const stringY = (index: number) => 20 + index * 24;
const nutX = 44;
const fretWidth = 48;
const fretX = (fret: number) => nutX + (fret - 0.5) * fretWidth;
const INLAY_FRETS = [3, 5, 7, 9, 12];

type Voicing = (number | null)[];

function isVoicing(value: unknown): value is Voicing {
  return (
    Array.isArray(value) &&
    value.length === 6 &&
    value.every(
      (fret) => fret === null || (Number.isInteger(fret) && fret >= 0 && fret <= 12),
    )
  );
}

export default function FretboardDiagram({
  chord,
  showCaption = true,
  voicing: suppliedVoicing,
}: {
  chord: string;
  showCaption?: boolean;
  voicing?: Voicing | null;
}) {
  const [voicing, setVoicing] = useState<Voicing | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    if (suppliedVoicing !== undefined) return;
    let active = true;
    setVoicing(null);
    setUnavailable(false);
    if (!chord || chord === "N") return;

    fetch(`/api/theory/voicing?chord=${encodeURIComponent(chord)}`)
      .then((response) => {
        if (!response.ok) throw new Error(`voicing failed (${response.status})`);
        return response.json() as Promise<unknown>;
      })
      .then((data) => {
        if (!active) return;
        if (isVoicing(data)) setVoicing(data);
        else setUnavailable(true);
      })
      .catch(() => {
        if (active) setUnavailable(true);
      });

    return () => {
      active = false;
    };
  }, [chord]);

  const frets = (suppliedVoicing ?? voicing)?.map((fret) => (fret === null ? "x" : String(fret))).join(" ");
  const caption =
    frets ??
    (unavailable
      ? "Fingering unavailable"
      : chord === "N"
        ? "No chord"
        : "Finding a fingering…");

  const highestFret = Math.max(
    0,
    ...(suppliedVoicing ?? voicing ?? []).filter((fret): fret is number => fret !== null),
  );
  const lastFret = Math.max(4, highestFret);
  const rightEdge = nutX + lastFret * fretWidth;
  const viewBoxWidth = rightEdge + 12;
  const maxWidth = lastFret > 4 ? Math.min(560, viewBoxWidth) : 320;
  const inlays = INLAY_FRETS.filter((fret) => fret <= lastFret);

  return (
    <figure className="fretboard-panel">
      <svg
        className="fretboard"
        viewBox={`0 0 ${viewBoxWidth} 160`}
        style={{ maxWidth }}
        role="img"
        aria-label={`Fretboard diagram for ${chord}`}
      >
        {inlays.flatMap((fret) =>
          fret === 12
            ? [86, 122].map((cy) => (
                <circle
                  key={`inlay-${fret}-${cy}`}
                  cx={fretX(fret)}
                  cy={cy}
                  r="3"
                  className="fret-inlay"
                />
              ))
            : [
                <circle
                  key={`inlay-${fret}`}
                  cx={fretX(fret)}
                  cy="104"
                  r="3"
                  className="fret-inlay"
                />,
              ],
        )}
        {[0, 1, 2, 3, 4, 5].map((string) => (
          <line
            key={`string-${string}`}
            x1="12"
            x2={rightEdge}
            y1={stringY(string)}
            y2={stringY(string)}
            className="fret-string"
            strokeWidth={1.6 - string * 0.16}
          />
        ))}
        {Array.from({ length: lastFret + 1 }, (_, fret) => (
          <line
            key={`fret-${fret}`}
            x1={nutX + fret * fretWidth}
            x2={nutX + fret * fretWidth}
            y1="20"
            y2="140"
            className={fret === 0 ? "fret-nut" : "fret-wire"}
          />
        ))}
        {voicing?.map((fret, string) => {
          if (fret === null) {
            const y = stringY(string);
            return (
              <path
                key={`mute-${string}`}
                d={`M25 ${y - 3} l6 6 M31 ${y - 3} l-6 6`}
                className="fret-mute"
              />
            );
          }
          if (fret === 0) {
            return (
              <circle
                key={`open-${string}`}
                cx="28"
                cy={stringY(string)}
                r="4"
                className="fret-open"
              />
            );
          }
          return (
            <circle
              key={`dot-${string}`}
              cx={fretX(fret)}
              cy={stringY(string)}
              r="7"
              className="fret-dot"
            />
          );
        })}
      </svg>
      {showCaption && (
        <figcaption className="specimen-caption">
          <span className="specimen-chord mono">{chord}</span>
          <span className="specimen-frets mono">{caption}</span>
        </figcaption>
      )}
    </figure>
  );
}

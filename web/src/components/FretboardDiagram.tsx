import { useEffect, useState } from "react";

const stringY = (index: number) => 20 + index * 24;
const fretX = (fret: number) => 44 + (fret - 0.5) * 48;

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

export default function FretboardDiagram({ chord }: { chord: string }) {
  const [voicing, setVoicing] = useState<Voicing | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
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

  const frets = voicing?.map((fret) => (fret === null ? "x" : String(fret))).join(" ");
  const caption =
    frets ??
    (unavailable
      ? "Fingering unavailable"
      : chord === "N"
        ? "No chord"
        : "Finding a fingering…");

  return (
    <figure className="fretboard-panel">
      <svg
        className="fretboard"
        viewBox="0 0 248 160"
        role="img"
        aria-label={`Fretboard diagram for ${chord}`}
      >
        {[3, 5].map((fret) => (
          <circle key={`inlay-${fret}`} cx={fretX(fret)} cy="104" r="3" className="fret-inlay" />
        ))}
        {[0, 1, 2, 3, 4, 5].map((string) => (
          <line
            key={`string-${string}`}
            x1="12"
            x2="236"
            y1={stringY(string)}
            y2={stringY(string)}
            className="fret-string"
            strokeWidth={1.6 - string * 0.16}
          />
        ))}
        {[0, 1, 2, 3, 4].map((fret) => (
          <line
            key={`fret-${fret}`}
            x1={44 + fret * 48}
            x2={44 + fret * 48}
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
      <figcaption className="specimen-caption">
        <span className="specimen-chord mono">{chord}</span>
        <span className="specimen-frets mono">{caption}</span>
      </figcaption>
    </figure>
  );
}

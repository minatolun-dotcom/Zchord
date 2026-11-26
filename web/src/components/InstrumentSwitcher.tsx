const COMING_LATER = ["Ukulele", "Piano", "Bass", "Mandolin", "Banjo"];

export default function InstrumentSwitcher() {
  return (
    <fieldset className="instrument-switcher">
      <legend>Instrument</legend>
      <div className="instrument-row">
        <button type="button" className="instrument is-active" aria-pressed="true">
          Acoustic guitar
        </button>
        {COMING_LATER.map((name) => (
          <button
            key={name}
            type="button"
            className="instrument"
            disabled
            aria-pressed="false"
          >
            {name}
            <span className="instrument-later">coming later</span>
          </button>
        ))}
      </div>
    </fieldset>
  );
}

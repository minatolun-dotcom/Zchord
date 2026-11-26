export const MUSIC_FACTS = [
  "A guitar's six strings are tuned four fifths apart — except the top two, a major third.",
  "The fret that makes a guitar sound an octave higher is the twelfth.",
  "A chord's name comes from its root note; the quality says whether it sounds bright or sad.",
  "Most pop songs use just four chords — the same four, in a different order.",
  "Your ear needs both the note and its octave to tell two identical notes apart.",
  "A capo shortens the vibrating length of every string, raising the whole guitar by semitones.",
  "The human ear can hear roughly twenty to twenty thousand vibrations per second.",
];

export default function LoadingBeat() {
  return (
    <div className="loading-beat" data-testid="loading-beat">
      <div className="beat-orbit" aria-hidden="true">
        <span className="beat-dot" />
        <span className="beat-dot" />
        <span className="beat-dot" />
      </div>
    </div>
  );
}

export function MusicQuote() {
  const fact = MUSIC_FACTS[Math.floor(Date.now() / 8000) % MUSIC_FACTS.length];
  return <blockquote className="music-quote">“{fact}”</blockquote>;
}

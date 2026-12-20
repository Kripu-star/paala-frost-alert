const WORDS = ["Frost alert", "पाला चेतावनी", "One missed call to join", "Hindi voice call", "Press 1 when done", "No app needed"];

// A scrolling strip of what Paala is, twice over so the loop is seamless.
export function Ticker() {
  const run = [...WORDS, ...WORDS];
  return (
    <div className="ticker" aria-hidden>
      <div className="ticker-track">
        {run.map((w, i) => (
          <span key={i}>{w} ✦</span>
        ))}
      </div>
    </div>
  );
}

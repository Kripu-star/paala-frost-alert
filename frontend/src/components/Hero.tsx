interface Props {
  started: boolean;
  onStart: () => void;
}

export function Hero({ started, onStart }: Props) {
  return (
    <header className="hero">
      <div className="hero-tags">
        <p className="kicker">Paala · पाला · frost</p>
        <p className="sticker sticker-mint">No app needed</p>
        <p className="sticker sticker-butter">Works on any phone</p>
      </div>
      <h1>
        The frost comes before dawn.
        <br />
        <mark>The warning has to come the evening before.</mark>
      </h1>
      <p className="lede">
        On a clear, still winter night, the fields lose their heat to the open sky. By sunrise the frost can
        burn mustard flowers. Water the field that evening and the wet soil keeps the crop warmer through the
        night. Hear about it the next morning and it is too late.
      </p>
      <p className="lede">
        Paala <strong>calls the farmer</strong> the evening before the frost night, in Hindi: what to do, and
        why. No smartphone, no internet, no reading. Joining takes one missed call.
      </p>
      <div className="hero-actions">
        {!started && (
          <button className="btn btn-big" onClick={onStart}>
            Try it as a Ganganagar farmer →
          </button>
        )}
        <a className="btn btn-big btn-ghost" href="#try-call">
          📞 Call it yourself
        </a>
      </div>
      <p className="hero-note">The web demo replays a real forecast. No phone is called from this page.</p>
    </header>
  );
}

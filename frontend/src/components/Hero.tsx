interface Props {
  started: boolean;
  onStart: () => void;
}

export function Hero({ started, onStart }: Props) {
  return (
    <header className="hero">
      <p className="kicker">Paala · पाला · frost</p>
      <h1>
        The frost comes before dawn.
        <br />
        <mark>The warning has to come the evening before.</mark>
      </h1>
      <p className="lede">
        On a clear, still winter night, the fields lose their heat to the open sky. By sunrise the frost can
        burn mustard flowers. Water the field that evening and the wet soil keeps the crop warmer through the night. Hear about it the next
        morning and it is too late.
      </p>
      <p className="lede">
        Paala <strong>calls the farmer</strong> the evening before the frost night, in Hindi: what to do, and
        why. No smartphone, no internet, no reading. Joining takes one missed call.
      </p>
      {!started && (
        <button className="btn btn-big" onClick={onStart}>
          Try it as a Ganganagar farmer →
        </button>
      )}
      <p className="hero-note">A replay of a real forecast. No phone is called from this page.</p>
    </header>
  );
}

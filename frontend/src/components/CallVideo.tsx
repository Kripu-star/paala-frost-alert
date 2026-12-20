// A recording of a real Paala call on a real phone: proof for anyone whose
// phone can't be called on our Twilio trial. Set VITE_DEMO_VIDEO_URL to a
// YouTube link (unlisted is fine) or a direct .mp4 URL; unset, nothing shows.
const URL_SETTING: string = import.meta.env.VITE_DEMO_VIDEO_URL || "";
export const HAS_CALL_VIDEO = URL_SETTING !== "";

function youtubeEmbed(url: string): string | null {
  const m = /(?:youtu\.be\/|youtube\.com\/(?:watch\?v=|shorts\/|embed\/))([\w-]{11})/.exec(url);
  return m ? `https://www.youtube-nocookie.com/embed/${m[1]}?rel=0` : null;
}

const MOMENTS = [
  "Missed call to the Paala line",
  "Paala calls back: press 2, type the PIN",
  "The Paala number, read out in Hindi",
  "17:30 frost call: the Hindi alert",
  "Press 1: the reply is saved",
];

export function CallVideo({ url = URL_SETTING }: { url?: string }) {
  if (!url) return null;
  const embed = youtubeEmbed(url);

  return (
    <section className="video" aria-labelledby="video-title">
      <div className="video-frame">
        {embed ? (
          <iframe
            src={embed}
            title="A real Paala call, recorded on a phone"
            allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen"
            allowFullScreen
            loading="lazy"
          />
        ) : (
          <video controls playsInline preload="metadata" src={url} />
        )}
      </div>
      <div className="video-text">
        <p className="sticker sticker-mint">Not a mock-up</p>
        <h2 id="video-title">Watch a real call</h2>
        <p>
          Recorded on a real phone, start to finish, with the same code this page runs. No editing beyond
          trimming the ends.
        </p>
        <ol className="video-moments">
          {MOMENTS.map((m) => (
            <li key={m}>{m}</li>
          ))}
        </ol>
      </div>
    </section>
  );
}

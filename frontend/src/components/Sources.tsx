const SOURCES = [
  { label: "FAO, Frost Protection: fundamentals, practice and economics", url: "https://www.fao.org/4/y7223e/y7223e00.htm" },
  { label: "IMD, cold wave and ground frost guide for agriculture", url: "https://mausam.imd.gov.in/mumbai/mcdata/eng_cwave.pdf" },
  { label: "Open-Meteo forecasts", url: "https://open-meteo.com" },
  { label: "Meteostat station records", url: "https://meteostat.net" },
];

export function Sources() {
  return (
    <footer className="sources">
      <h2>Where the numbers come from</h2>
      <ul>
        {SOURCES.map((s) => (
          <li key={s.url}>
            <a href={s.url} target="_blank" rel="noreferrer">{s.label}</a>
          </li>
        ))}
      </ul>
      <p>Built for WinterHacks 2026. Code is MIT licensed.</p>
    </footer>
  );
}

# Paala web demo

The judge demo: replays the Ganganagar frost night of 13 January 2026 in a phone-style chat. It never sends to a phone.

```bash
npm install
npm run dev          # http://localhost:5173, open /#demo to skip the intro
npm run build        # output in dist/, served by Amplify
```

- `VITE_API_URL` empty (default): uses the built-in mock in `src/api/mock/`.
- `VITE_API_URL=https://…`: calls the demo API described in [API.md](API.md).
- The mock holds the real frost rule output. Regenerate it after changing `data/crops.yaml` or the rule: `npm run mock` (needs the repo's Python `.venv`).

## Layout

- `src/api/`: API types, the real client and the mock behind one `DemoApi` interface.
- `src/components/`: one component per piece of the story (stage tabs, phone chat, why card, night chart, observed card).
- `src/styles.css`: the pastel brutalist theme; colours and borders are CSS variables at the top.

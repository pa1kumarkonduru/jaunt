# Bundled browser assets

The app serves these files locally; rendering routes and profiles needs no CDN.
Basemap tiles and explicit address searches are separate optional online requests.

| Library | Version | Source/license |
|---|---|---|
| Leaflet | 1.9.4 | `https://unpkg.com/leaflet@1.9.4/dist/`, BSD-2-Clause, `LEAFLET-LICENSE` |
| Chart.js | 4.4.8 | `https://cdn.jsdelivr.net/npm/chart.js@4.4.8/dist/chart.umd.js`, MIT, `CHARTJS-LICENSE.md` |
| Tailwind CSS | 3.4.17 | Compiled utility stylesheet, MIT, `TAILWIND-LICENSE` |

Regenerate styles after changing utility classes (Node/npm and internet required):

```sh
npm exec --yes --package=tailwindcss@3.4.17 -- tailwindcss --content './src/web/index.html,./src/web/app.js' --output src/web/vendor/tailwind.css --minify
```

No Node runtime or build step is required to run the bundled application.

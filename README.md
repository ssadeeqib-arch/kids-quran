# Quran for Kids

Listen to the Quran with the teacher (Sheikh Al-Minshawi, "teaching Mushaf") and the children repeating after each verse.
Tajweed-coloured text, repeat any verse, works offline on Windows, Android and iPhone (install from the browser).

- `index.html`, `css/`, `js/`, `sw.js` — the app
- `data/surahs.json` — surah names and verse counts
- `data/tajweed.json`, `data/timing.json`, `data/report.md` — built by the "Build Tajweed text and verse timings" workflow
- `tools/` — the verse-boundary finder and its tests

Audio is streamed from mp3quran.net and saved on the device by the app's Offline tab.

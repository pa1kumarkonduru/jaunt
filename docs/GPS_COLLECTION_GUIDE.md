# GPS collection guide

Record outdoors with high-accuracy location enabled at 1–5 second intervals. Preserve timestamp (UTC), latitude, longitude, reported horizontal accuracy, optional heading, device/model and sampling setting. Record starts, stops, turns, crossings and any U-turns; independently draw or capture the intended route before reviewing match output. Export original GPX or CSV unchanged and place it under `data/real/` (gitignored). Avoid recording home addresses; minimize data, obtain consent for others, and redact sensitive starts/ends before sharing.

Use a CSV header `id,timestamp,latitude,longitude,accuracy_m[,heading]`. Keep original trace, reference route, metadata and generated evaluation result separately. No real validation has been performed yet.

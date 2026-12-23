# Spec (placeholder)
Features: admin topics/difficulty/sample papers; daily timed paper; per-question answer+time; reports; adaptive next paper; local generator via claude -p.
Stack: React (frontend) + FastAPI on Render free plan (API) + Supabase free plan (Postgres, Google auth, private Storage); Python generator on the home computer using claude -p. AI runs only on the home computer.

## Prerequisites (hardware)

Hosting is all free cloud (Render + Supabase), so hardware needs are small.

### Admin / generator computer
- Any laptop or desktop from the last ~8 years; 8 GB RAM comfortable (4 GB OK without Docker).
- ~5 GB free disk (Node, Python, repo, sample papers; +1-2 GB if using Docker).
- Windows, macOS or Linux.
- Normal broadband; `claude -p` needs to be online.
- Only needs to be on when generating papers. Generate in batches (weekly/monthly) so the app works while the computer is off.
- Docker Desktop is optional: needs virtualisation enabled, WSL2 on Windows, ~4 GB RAM.

### Family devices (exam takers)
- Any device with a modern browser (Chrome, Safari, Edge, Firefox from the last 2-3 years).
- Screen ~10 inches or larger recommended; phones work but are cramped.
- Keyboard or touchscreen only; no webcam or microphone.
- Wi-Fi to load papers and save answers. Save progress locally in the browser so a brief dropout loses nothing.

### Not needed
- No server, NAS, Raspberry Pi or always-on PC.
- No GPU (generation runs on Anthropic's side).
- No static IP or router configuration.

### Free-tier limits to watch
- Supabase free: 500 MB database, 1 GB storage; projects pause after ~7 days of inactivity (daily use avoids this).
- Render free: instances sleep after ~15 minutes idle (slow first load); 512 MB RAM; no persistent disk, so files go to Supabase Storage.
- Claude usage: `claude -p` draws on plan limits or API credits; batch generation keeps this predictable.

Optional: a printer for paper copies; a second monitor for reviewing generated papers.

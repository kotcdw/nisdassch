# Deploy SIONAI to the VPS — one step

This is for `nisdas.com` on Hostinger (`191.215.36.155`).
Everything is free. No signups during this step.

## 1. Push your local commits (already done)

Code is at `kotcdw/nisdassch` on GitHub.

## 2. SSH into the VPS once

From PowerShell on your laptop:

```powershell
ssh root@191.215.36.155
```

(It'll ask for the password or use your ED25519 key you set up earlier.)

## 3. Run the upgrade script

Once logged into the VPS:

```bash
cd /opt/nisdas          # or wherever you cloned the repo on the VPS
bash deploy/vps-upgrade.sh
```

The script is idempotent — safe to re-run any time.
It checks RAM and disk, installs pgvector, migrates the DB, seeds sources,
builds the Vue frontend, restarts Django and (if RAM allows) starts n8n.

Allow ~15 minutes for the initial corpus seeding.

## 4. Add the two free LLM keys

The script prints a reminder at the end. Sign up at:

- https://console.groq.com — copy the key, add `AI_GROQ_API_KEY=gsk_...` to `.env`
- https://aistudio.google.com — "Get API key", add `AI_GEMINI_API_KEY=AI...` to `.env`

Also add this line:
```
AI_ROTATION_PROVIDERS=groq,gemini,ollama
```

Then restart Django (the script's Phase B4 covers this — just re-run `bash deploy/vps-upgrade.sh --skip-corpus`).

## 5. Visit the site

https://nisdas.com → sign in → open SIONAI chat → ask "what does the NaCCa JHS Science curriculum say about photosynthesis?"

Reply will arrive with inline source badges.

## Troubleshooting

- `pgvector install failed` — the VPS Postgres doesn't have apt packages for it; the Docker compose version should install it automatically. Tell me and I'll rebuild the Docker image.
- `embedding warm-up failed` — RAM may be too tight. The script auto-picks a smaller model on < 1.5 GB; if it still fails you can run `--skip-corpus` and just use the LLM rotation without RAG.
- `frontend build failed` — install Node 20+ first: `curl -fsSL https://deb.nodesource.com/setup_20.x | sudo bash -` then `sudo apt install -y nodejs`.

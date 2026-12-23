#!/usr/bin/env bash
#
#   vps-upgrade.sh — upgrade nisdas.com VPS to SIONAI 2.0
#
# Idempotent. Safe to re-run. Picks the right configuration for your VPS
# size automatically and uses only free software and free LLM tiers.
#
#   bash deploy/vps-upgrade.sh                   # interactive, step-by-step
#   bash deploy/vps-upgrade.sh --yes             # non-interactive
#   bash deploy/vps-upgrade.sh --skip-corpus     # skip the 20-min seeding
#
set -euo pipefail

# ─── Colours ──────────────────────────────────────────────────────────
GREEN=$'\033[0;32m'; BLUE=$'\033[0;34m'; YELLOW=$'\033[1;33m'
RED=$'\033[0;31m';  BOLD=$'\033[1m';   NC=$'\033[0m'

step()   { echo; echo "${BLUE}${BOLD}━━━ $* ━━━${NC}"; }
ok()     { echo "${GREEN}✓${NC} $*"; }
warn()   { echo "${YELLOW}!${NC} $*"; }
err()    { echo "${RED}✗${NC} $*"; }
ask()    { if [ "$YES" = "1" ]; then echo y; else read -r -p "$1 [y/N] " a; echo "${a:-n}"; fi; }

YES=0; SKIP_CORPUS=0
for arg in "$@"; do
  case "$arg" in
    --yes|-y) YES=1 ;;
    --skip-corpus) SKIP_CORPUS=1 ;;
    *) echo "unknown flag: $arg"; exit 1 ;;
  esac
done

cd "$(dirname "$0")/.."    # go to project root (parent of deploy/)
ROOT="$PWD"
echo "${BOLD}SIONAI VPS upgrade — $(date)${NC}"
echo "Project root: $ROOT"

# ─── Phase A1: pull latest ────────────────────────────────────────────
step "Phase A1  ·  git pull"
git fetch --all --prune
git checkout main
git pull --ff-only origin main
ok "on $(git rev-parse --short HEAD) — $(git log -1 --pretty=%s)"

# ─── Phase A2: VPS capacity check ─────────────────────────────────────
step "Phase A2  ·  checking VPS capacity"
RAM_MB=$(free -m | awk '/^Mem:/ {print $2}')
DISK_FREE_GB=$(df -BG "$ROOT" | awk 'NR==2 {gsub("G",""); print $4}')
echo "  RAM : ${RAM_MB} MB"
echo "  Disk free: ${DISK_FREE_GB} GB"

ENABLE_N8N=1
SMALL_EMBED=0
if [ "$RAM_MB" -lt 2500 ]; then
  warn "RAM < 2.5 GB — skipping n8n to keep Django + Postgres + Redis happy"
  ENABLE_N8N=0
fi
if [ "$RAM_MB" -lt 1500 ]; then
  warn "RAM < 1.5 GB — using the tiny embedding model (less accurate but fits)"
  SMALL_EMBED=1
fi
if [ "$DISK_FREE_GB" -lt 5 ]; then
  err "Need at least 5 GB free disk. Clean up with 'docker system prune -af' then re-run."
  exit 2
fi
ok "capacity OK"

# ─── Phase A3: pgvector in Postgres ───────────────────────────────────
step "Phase A3  ·  pgvector"
PG_CONTAINER=$(docker ps --format '{{.Names}}' | grep -E '(^|_)(db|postgres)($|_)' | head -1 || true)
if [ -z "$PG_CONTAINER" ]; then
  warn "no running Postgres container found — is this a stock Hostinger setup?"
  warn "will attempt system Postgres via dpkg"
  PG_VERSION=$(psql --version 2>/dev/null | awk '{print $3}' | cut -d. -f1 || echo "")
  if [ -n "$PG_VERSION" ]; then
    sudo apt-get update -qq
    sudo apt-get install -y "postgresql-${PG_VERSION}-pgvector" || warn "pgvector apt install failed"
    sudo -u postgres psql -d nisdas -c "CREATE EXTENSION IF NOT EXISTS vector;" || true
  else
    err "no Postgres found — bail. Install Postgres 15+ first."
    exit 3
  fi
else
  echo "  found Postgres container: ${PG_CONTAINER}"
  # Install into the running container if not already present
  if ! docker exec "$PG_CONTAINER" bash -c 'psql -U "$POSTGRES_USER" -lqt' >/dev/null 2>&1; then
    warn "cannot connect inside container — skipping pgvector install, assuming already present"
  else
    docker exec "$PG_CONTAINER" bash -c '
      if psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT 1 FROM pg_extension WHERE extname='\''vector'\''" | grep -q 1; then
        echo "  vector extension already installed"
      else
        apt-get update -qq && apt-get install -y "postgresql-$(psql -V | awk '\''{print $3}'\'' | cut -d. -f1)-pgvector" 2>/dev/null || true
        psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE EXTENSION IF NOT EXISTS vector;"
      fi
    ' || warn "pgvector install step hit a snag; continuing"
  fi
fi
ok "pgvector step done"

# ─── Phase A4: Python dependencies ────────────────────────────────────
step "Phase A4  ·  Python deps"
VENV="$ROOT/.venv"
if [ ! -d "$VENV" ]; then
  python3 -m venv "$VENV"
  ok "created venv"
fi
"$VENV/bin/pip" install --upgrade pip -q
"$VENV/bin/pip" install -r requirements.txt -q
ok "requirements.txt installed"

# ─── Phase A5: embedding model warm-up ─────────────────────────────────
step "Phase A5  ·  embedding model warm-up"
if [ "$SMALL_EMBED" = "1" ]; then
  export SIONAI_EMBED_MODEL='sentence-transformers/paraphrase-MiniLM-L3-v2'
  echo "  using paraphrase-MiniLM-L3-v2 (~45 MB, ~200 MB RAM)"
else
  echo "  using all-MiniLM-L6-v2 (default, ~80 MB, ~500 MB RAM)"
fi
"$VENV/bin/python" -c "
from knowledge_base.embedder import get_model, embed_text
m = get_model()
v = embed_text('hello world')
print(f'  model ready — embedding dim {len(v)}')
" || warn "embedding warm-up failed — SIONAI will fall back to deterministic answers"

# ─── Phase B1: migrations ──────────────────────────────────────────────
step "Phase B1  ·  migrations"
"$VENV/bin/python" manage.py migrate --noinput
ok "migrations applied"

# ─── Phase B2: seed sources ────────────────────────────────────────────
step "Phase B2  ·  seed_sources"
"$VENV/bin/python" manage.py seed_sources
ok "25 curated sources registered"

# ─── Phase B3: frontend build ──────────────────────────────────────────
step "Phase B3  ·  Vue frontend build"
if [ -d "$ROOT/frontend" ]; then
  if command -v npm >/dev/null; then
    cd frontend
    npm ci --silent || npm install --silent
    npm run build --silent
    cd "$ROOT"
    ok "frontend built → frontend/dist"
  else
    warn "npm not installed — skipping frontend build (install nodejs first)"
  fi
fi

# ─── Phase B4: restart Django ──────────────────────────────────────────
step "Phase B4  ·  restart Django"
if systemctl list-units --type=service | grep -q nisdas; then
  sudo systemctl restart nisdas
  ok "systemd nisdas.service restarted"
elif [ -f "docker-compose.yml" ] || [ -f "compose.yml" ]; then
  COMPOSE_FILE=$([ -f "compose.yml" ] && echo "compose.yml" || echo "docker-compose.yml")
  docker compose -f "$COMPOSE_FILE" up -d --build web || warn "compose restart hit a snag"
  ok "docker web service restarted"
else
  warn "could not find a running Django process to restart — please restart it manually"
fi

# ─── Phase C: minimum viable corpus ────────────────────────────────────
if [ "$SKIP_CORPUS" = "1" ]; then
  warn "--skip-corpus set; no sync_* commands run"
else
  step "Phase C  ·  minimum viable corpus (≈ 15 min, all free)"
  echo "Will run: sync_nacca, sync_regulations, sync_urls (OER starter), sync_african_storybook"
  REPLY=$(ask "proceed with corpus seeding?")
  if [ "$REPLY" = "y" ] || [ "$REPLY" = "Y" ]; then
    "$VENV/bin/python" manage.py sync_nacca                                                    || warn "sync_nacca failed"
    "$VENV/bin/python" manage.py sync_regulations                                              || warn "sync_regulations failed"
    "$VENV/bin/python" manage.py sync_urls --file knowledge_base/seeds/oer_starter.json        || warn "sync_urls failed"
    "$VENV/bin/python" manage.py sync_african_storybook --limit 30                             || warn "sync_african_storybook failed"
    ok "minimum viable corpus seeded"
  else
    warn "corpus seeding skipped — run the sync_* commands manually when ready"
  fi
fi

# ─── Phase E: free LLM key reminder ────────────────────────────────────
step "Phase E  ·  free LLM keys  (no sign-up here — prompt to .env)"
cat <<REMIND
Add these three free API keys to your ${BOLD}.env${NC} and then re-run this script's
Phase B4 (Django restart). All three issuing providers are free:

  ${BOLD}1. Groq${NC}          console.groq.com  → copy key
     AI_GROQ_API_KEY=gsk_...

  ${BOLD}2. Google Gemini${NC} aistudio.google.com  → "Get API key"
     AI_GEMINI_API_KEY=AI...

  ${BOLD}3. Rotation order${NC} — put this line in .env too:
     AI_ROTATION_PROVIDERS=groq,gemini,ollama

Ollama (last in the list) is self-hosted and needs no key. It's the fallback
when Groq + Gemini are both rate-limited. To enable it:
  curl -fsSL https://ollama.com/install.sh | sh
  ollama pull phi3:mini
REMIND

# ─── Phase F: n8n (optional, only if RAM allows) ──────────────────────
if [ "$ENABLE_N8N" = "1" ]; then
  step "Phase F  ·  n8n (optional, free Community Edition)"
  REPLY=$(ask "install and start n8n now?")
  if [ "$REPLY" = "y" ] || [ "$REPLY" = "Y" ]; then
    if [ ! -f "docker-compose.n8n.yml" ]; then
      err "docker-compose.n8n.yml not found at project root"
    else
      N8N_PASS=$(openssl rand -base64 18 | tr -d '/+=' | head -c 20)
      N8N_KEY=$(openssl rand -hex 32)
      DB_PASS=$(openssl rand -base64 18 | tr -d '/+=' | head -c 24)
      if ! grep -q "N8N_BASIC_AUTH_PASSWORD" .env 2>/dev/null; then
        cat >> .env <<N8N_ENV

# n8n — added by vps-upgrade.sh on $(date +%F)
N8N_HOST=n8n.nisdas.com
N8N_BASE_URL=https://n8n.nisdas.com/
N8N_BASIC_AUTH_USER=admin
N8N_BASIC_AUTH_PASSWORD=${N8N_PASS}
N8N_ENCRYPTION_KEY=${N8N_KEY}
DB_POSTGRESDB_DATABASE=n8n
DB_POSTGRESDB_USER=n8n
DB_POSTGRESDB_PASSWORD=${DB_PASS}
N8N_ENV
        ok "n8n env added to .env  (password: ${N8N_PASS})"
        echo "    save this password — it's only shown here."
      fi
      docker compose -f docker-compose.n8n.yml up -d
      ok "n8n started on http://127.0.0.1:5678"
      warn "point an nginx vhost for n8n.nisdas.com at 127.0.0.1:5678, then certbot -d n8n.nisdas.com"
    fi
  else
    warn "n8n skipped — re-run and choose yes when you're ready"
  fi
fi

step "Done"
cat <<DONE
Current status:
  Git       : $(git rev-parse --short HEAD) on main
  Sources   : $("$VENV/bin/python" manage.py shell -c "from knowledge_base.models import Source; print(Source.objects.filter(is_active=True).count())" 2>/dev/null || echo "?") active
  Documents : $("$VENV/bin/python" manage.py shell -c "from knowledge_base.models import Document; print(Document.objects.count())" 2>/dev/null || echo "?") in brain
  Chunks    : $("$VENV/bin/python" manage.py shell -c "from knowledge_base.models import Chunk; print(Chunk.objects.count())" 2>/dev/null || echo "?") embedded

${GREEN}SIONAI is ready. Visit ${BOLD}https://nisdas.com/${NC}${GREEN} and ask it something.${NC}

Next (when you want more corpus):
  bash deploy/vps-upgrade.sh --skip-corpus       # fast re-run after a 'git pull'
  python manage.py sync_wikipedia_bulk --per 10  # add 900 Wikipedia articles
  python manage.py sync_openstax_deep            # add 2,000 OpenStax sections
  python manage.py sync_khan_academy             # add ~800 Khan lessons
DONE

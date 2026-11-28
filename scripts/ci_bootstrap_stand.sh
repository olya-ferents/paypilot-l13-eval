#!/usr/bin/env bash
set -euo pipefail

stand_path="../paypilot-stand-shared"
stand_revision="74f1995ca8e8e64e4526e374535c2c4e71a2bde1"

if [ -e "$stand_path" ]; then
  echo "Refusing to overwrite an existing stand at $stand_path" >&2
  exit 1
fi

if [ -n "${OPENROUTER_API_KEY:-}" ]; then
  provider="openrouter"
  model="anthropic/claude-haiku-5.5"
elif [ -n "${ANTHROPIC_API_KEY:-}" ]; then
  provider="anthropic"
  model="claude-haiku-5-5"
elif [ -n "${OPENAI_API_KEY:-}" ]; then
  provider="openai"
  model="gpt-5-mini"
else
  echo "Configure an agent API key in GitHub repository secrets." >&2
  exit 1
fi

git clone --no-checkout https://github.com/sergeytkachenko/paypilot-stand-shared.git "$stand_path"
git -C "$stand_path" checkout --detach "$stand_revision"

cat > "$stand_path/.env" <<EOF
PROFILE=${PROFILE:-clean}
DEFECTS=
CLOCK_OVERRIDE=${CLOCK_OVERRIDE:-2026-09-15T10:00:00Z}
LLM_PROVIDER=$provider
LLM_MODEL=$model
OPENROUTER_API_KEY=${OPENROUTER_API_KEY:-}
ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY:-}
OPENAI_API_KEY=${OPENAI_API_KEY:-}
EOF

docker compose -f "$stand_path/docker-compose.yml" --project-directory "$stand_path" up -d --build stand
for attempt in $(seq 1 40); do
  if curl -fsS http://localhost:8000/health >/dev/null 2>&1; then
    docker compose -f "$stand_path/docker-compose.yml" --project-directory "$stand_path" exec -T stand python scripts/doctor.py
    exit 0
  fi
  sleep 2
done
echo "PayPilot stand did not become healthy." >&2
exit 1

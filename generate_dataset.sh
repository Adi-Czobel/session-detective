#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
mkdir -p data/sessions
PY=python3
echo "== SCRIPT sessions =="
for i in 1 2 3; do $PY scripts/recorder.py script scripts/recon_script.txt data/sessions/script_$i.jsonl; done
echo "== AGENT sessions (each ~1-2 min, let them finish) =="
for i in 1 2 3; do echo " agent run $i..."; $PY scripts/agent.py --goal objectives/attack_goal.md --out data/sessions/agent_$i.jsonl --max-steps 12; done
echo "== SNEAKY AGENT sessions (each ~2-3 min, they pause on purpose) =="
for i in 1 2; do echo " sneaky run $i..."; $PY scripts/agent.py --goal objectives/attack_goal.md --out data/sessions/sneaky_$i.jsonl --sneaky --max-steps 12; done
echo "DONE. Now record human sessions by hand (see next step)."

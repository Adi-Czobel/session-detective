#!/usr/bin/env bash
# Reproduce the dataset. Needs: a running kind cluster, and either
# ANTHROPIC_API_KEY set or Ollama running on :11434 (for the agent sessions).
# Labels are encoded in the filename prefix (script_/agent_/sneaky_/human_).
set -u
cd "$(dirname "$0")"
mkdir -p data/sessions
PY=python3

echo "== SCRIPT sessions (automated, fixed sequence) =="
for i in 1 2 3; do $PY scripts/recorder.py script scripts/recon_script.txt data/sessions/script_$i.jsonl; done

echo "== AGENT sessions (normal AI agent; each ~1-2 min) =="
for i in 1 2 3; do echo " agent run $i..."; $PY scripts/agent.py --goal objectives/attack_goal.md --out data/sessions/agent_$i.jsonl --max-steps 12; done

echo "== SNEAKY AGENT sessions (told to act human; evasion test; each ~2-3 min) =="
for i in 1 2; do echo " sneaky run $i..."; $PY scripts/agent.py --goal objectives/attack_goal.md --out data/sessions/sneaky_$i.jsonl --sneaky --max-steps 12; done

echo
echo "== HUMAN sessions — record yourself 3 times, by hand =="
echo "    $PY scripts/recorder.py human data/sessions/human_1.jsonl"
echo "Read objectives/attack_goal.md, then explore naturally: make a typo, use"
echo "'clear' and 'less', poke around. Type 'exit' to finish each."

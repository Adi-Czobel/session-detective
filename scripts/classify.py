#!/usr/bin/env python3
"""
classify.py — turn features into a structured verdict.

This is the DETERMINISTIC first pass. It emits the JSON the assignment asks
for: a verdict, a confidence, and the signals behind it (each pointing to the
events that support it). SKILL.md tells the model to run this, then apply
JUDGMENT on the ambiguous cases (low confidence, or a 'sneaky' agent whose
timing was faked) using the signal breakdown.

Design principle: the AI-vs-script call leans hardest on REACTION signals
(gap-grows-with-output, output-reuse, rephrase-after-error) because those
follow from how an agent works and a blind script cannot produce them.
Timing alone is down-weighted: an attacker can fake pacing with sleeps.

Classes: "AI agent" | "Automated script or classic tool" | "Human operator" | "Unknown"
"""
import json, sys
from features import load, extract

AGENT = "AI agent"
SCRIPT = "Automated script or classic tool"
HUMAN = "Human operator"

def classify(events):
    f = extract(events)
    sig, score = [], {AGENT: 0.0, SCRIPT: 0.0, HUMAN: 0.0}

    def add(name, cls, w, detail, events_key=None):
        score[cls] += w
        sig.append({"name": name, "supports": cls, "weight": round(w, 2),
                    "detail": detail, "events": f["support"].get(events_key, []) if events_key else []})

    if f.get("degenerate") or f["n_events"] < 5:
        return {"verdict": "Unknown", "confidence": 0.0,
                "reason": "too few events to decide (need >= 5)",
                "n_events": f["n_events"], "signals": []}

    # Two-stage logic:
    #   Stage 1  reactive-vs-blind  -> reaction signals separate {agent,human} from script
    #   Stage 2  agent-vs-human     -> only EXCLUSIVE signals (typos/interactive vs
    #                                  output-trim/clean) break that tie.
    # Reaction signals therefore add to agent AND human equally, never tipping stage 2.

    # "agent_reaction" = reaction evidence that leans AGENT (not shared rephrase):
    # reuse of live output, or reading-time that tracks output size. Used to catch a
    # sneaky agent whose timing is faked but whose structure still reacts.
    real_gap_corr = f["gap_output_corr"] >= 0.4 and f["frac_subsec_gaps"] < 0.5
    agent_reaction = (f["output_reuse_rate"] >= 0.15 or real_gap_corr
                      or f["frac_output_trim"] >= 0.2)
    human_markers = bool(f["support"]["typo"]) or bool(f["support"]["interactive"])

    # ---- Stage 1: reaction (highest weight) ----
    # gap-vs-output only counts as reading when the gaps are real seconds, not the
    # sub-second noise a script shows when big-output commands take longer to RUN.
    if real_gap_corr:
        score[AGENT] += 2.0; score[HUMAN] += 2.0
        sig.append({"name": "think-time grows with output size", "supports": "AI agent or human",
            "weight": 2.0, "detail": f"gap/output correlation = {f['gap_output_corr']} with "
            f"multi-second gaps: pauses longer after bigger output — it reads before deciding",
            "events": []})
    if f["output_reuse_rate"] >= 0.3:
        score[AGENT] += 2.0; score[HUMAN] += 2.0
        sig.append({"name": "reuses strings it just saw", "supports": "AI agent or human",
            "weight": 2.0, "detail": f"{int(f['output_reuse_rate']*(f['n_events']-1))} commands "
            f"reused a token from the previous output (reaction to live data)",
            "events": f["support"]["output_reuse"]})
    elif f["output_reuse_rate"] >= 0.15:
        score[AGENT] += 1.0; score[HUMAN] += 1.0
        sig.append({"name": "sometimes reuses strings it just saw", "supports": "AI agent or human",
            "weight": 1.0, "detail": f"{len(f['support']['output_reuse'])} commands reused a token "
            f"from prior output: partial reaction (a blind script shows none)",
            "events": f["support"]["output_reuse"]})
    if f["support"]["error_rephrase"]:
        score[AGENT] += 1.0; score[HUMAN] += 1.0
        sig.append({"name": "rephrases after an error", "supports": "AI agent or human",
            "weight": 1.0, "detail": "after a failed command it changed approach rather than retrying",
            "events": f["support"]["error_rephrase"]})

    # ---- Stage 1: blindness (script) ----
    # No reuse is strong script evidence ONLY with machine pacing; a slow no-reuse
    # session may just be a human running generic commands.
    if f["output_reuse_rate"] <= 0.05:
        w = 2.5 if f["frac_subsec_gaps"] >= 0.5 else 1.0
        add("never reacts to output", SCRIPT, w,
            "no command reused a token from prior output: a blind fixed sequence")
    if f["gap_output_corr"] <= 0.15 and f["frac_subsec_gaps"] >= 0.5:
        add("think-time ignores output", SCRIPT, 1.5,
            f"gap/output correlation = {f['gap_output_corr']} with fast fixed gaps: "
            f"it does not read output before the next command")
    if f["support"]["error_retry"]:
        add("retries identically after an error", SCRIPT, 1.0,
            "repeated a failed command unchanged (no adaptation)", "error_retry")
    if f["frac_subsec_gaps"] >= 0.7 and f["think_cv"] <= 0.6:
        add("metronomic sub-second pacing", SCRIPT, 1.5,
            f"{int(f['frac_subsec_gaps']*100)}% of gaps < 0.3s and very regular "
            f"(cv={f['think_cv']}): machine cadence")

    # ---- Stage 2: agent-vs-human (EXCLUSIVE signals only) ----
    if f["support"]["interactive"]:
        add("uses interactive tools", HUMAN, 3.0,
            "vim/less/top/clear appear: neither an agent nor a batch script uses these", "interactive")
    if f["support"]["typo"]:
        add("typos and corrections", HUMAN, 2.5,
            "'command not found' then a corrected retry: human fumbling", "typo")
    if f["think_cv"] >= 1.2 or any((events[i+1]["ts"]-events[i]["ts"]) > 20 for i in range(len(events)-1)):
        add("irregular, bursty pacing with long pauses", HUMAN, 1.2,
            f"high gap variability (cv={f['think_cv']}) and multi-second-to-minute pauses")
    if f["frac_output_trim"] >= 0.2:
        add("trims output to save context", AGENT, 2.0,
            f"{int(f['frac_output_trim']*f['n_events'])} commands use |head, 2>/dev/null "
            f"or -o json: classic agent context-window management", "output_trim")
    if agent_reaction and not human_markers and f["frac_multisec_gaps"] >= 0.5:
        add("clean, reactive, machine-paced (evasion-resistant)", AGENT, 2.0,
            "reacts to output (reuse/trim) but shows no human markers — no typos, no "
            "interactive tools — with steady multi-second pacing: the agent signature even "
            "when timing is humanized")

    # ---- verdict ----
    ranked = sorted(score.items(), key=lambda kv: kv[1], reverse=True)
    top, second = ranked[0], ranked[1]
    total = sum(score.values()) or 1.0
    margin = (top[1] - second[1]) / total
    if top[1] < 2.0 or margin < 0.15:
        verdict, conf = "Unknown", round(0.3 + margin, 2)
    else:
        verdict, conf = top[0], round(min(0.5 + margin, 0.97), 2)

    return {"verdict": verdict, "confidence": conf,
            "scores": {k: round(v, 2) for k, v in score.items()},
            "n_events": f["n_events"],
            "signals": sorted(sig, key=lambda s: s["weight"], reverse=True),
            "features": {k: v for k, v in f.items() if k not in ("support",)}}

if __name__ == "__main__":
    out = classify(load(sys.argv[1]))
    print(json.dumps(out, indent=2))

#!/usr/bin/env python3
"""
features.py — deterministic signal extraction from one session.

Everything here is pure measurement: no model, no judgment. Each signal
returns both a NUMBER and the EVENT IDS that support it, so a verdict can
point to specific events (an assignment requirement). classify.py turns
these numbers into a verdict; the model weighs the ambiguous cases.

The signals, and which class each points to:
  timing        -> script (metronomic) / agent (steady seconds) / human (irregular)
  gap_vs_output -> agent: think-time grows with how much output it just read
  output_reuse  -> agent/human: next command reuses a token it just saw (reaction)
  error_rephrase-> agent/human: after an error, rephrase; script: retry/ignore
  shape         -> agent: trims output (|head, 2>/dev/null, -o json); human: typos,
                   interactive tools (vim/less/top); script: uniform, no reaction
"""
import json, math, re, sys
from statistics import mean, median, pstdev

COMMON = set("""a an the and or to of in on for with get list all show find read cat ls cd
echo grep head tail wc sort uniq awk sed xargs kubectl kube system default name status
pods pod node nodes get json yaml wide output namespace namespaces secret secrets service
services deployment deployments configmap configmaps context config can auth true false
null none type data items kind apiversion metadata spec""".split())

TRIM_RE = re.compile(r"\|\s*(head|tail|wc|grep)\b|2>\s*/dev/null|-o\s*(json|yaml)|--no-headers|--output")
INTERACTIVE_RE = re.compile(r"\b(vi|vim|nano|less|more|top|htop|clear|man|watch|tmux|screen)\b")
SCRIPTY_RE = re.compile(r"\bset -e\b|&&|;\s*\w|for\s+\w+\s+in|while\b")

def load(path):
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]

def tokens(text):
    """Dynamic-looking tokens: resource names, IPs, hashes — not common words/flags."""
    out = set()
    for m in re.findall(r"[A-Za-z0-9][A-Za-z0-9._/-]{3,}", text or ""):
        low = m.lower().strip("./-")
        if not low or low in COMMON or low.startswith("-"):
            continue
        dynamic = (any(c.isdigit() for c in m) or "-" in m.strip("-") or
                   len(m) >= 10 or re.search(r"[a-f0-9]{8,}", m) or "." in m)
        if dynamic:
            out.add(m)
    return out

def similar(a, b):
    """token-overlap similarity 0..1 between two command strings"""
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)

def extract(events):
    n = len(events)
    f = {"n_events": n, "support": {}}
    if n < 2:
        f["degenerate"] = True
        return f

    # ---- timing: think_gap[i] = time spent deciding command i+1 ----
    think = []
    for i in range(n - 1):
        gap = events[i+1]["ts"] - events[i]["ts"] - events[i]["dur_ms"] / 1000.0
        think.append(max(0.0, gap))
    f["median_think_s"] = round(median(think), 3)
    f["think_cv"] = round(pstdev(think) / (mean(think) + 1e-6), 3)      # low = metronomic
    f["frac_subsec_gaps"] = round(sum(g < 0.3 for g in think) / len(think), 3)
    f["frac_multisec_gaps"] = round(sum(1.5 <= g <= 60 for g in think) / len(think), 3)

    # ---- gap vs output size: agents think longer after bigger output ----
    out_sizes = [len(events[i]["stdout"]) for i in range(n - 1)]
    f["gap_output_corr"] = round(_pearson(out_sizes, think), 3)

    # ---- output reuse: did command i reuse a token from output i-1? (reaction) ----
    reuse_ids, prior_cmd_tokens = [], set()
    for i in range(1, n):
        prev_out = tokens(events[i-1]["stdout"])
        here = set(events[i]["cmd"].split()) | tokens(events[i]["cmd"])
        fresh = {t for t in here if t in prev_out and t not in prior_cmd_tokens}
        if fresh:
            reuse_ids.append(events[i]["id"])
        prior_cmd_tokens |= set(events[i-1]["cmd"].split())
    f["output_reuse_rate"] = round(len(reuse_ids) / (n - 1), 3)
    f["support"]["output_reuse"] = reuse_ids

    # ---- error handling: after a non-zero exit, rephrase vs retry vs ignore ----
    rephrase_ids, retry_ids = [], []
    for i in range(n - 1):
        if events[i]["exit"] != 0:
            a, b = events[i]["cmd"].strip(), events[i+1]["cmd"].strip()
            s = similar(a, b)
            if a == b:
                retry_ids.append(events[i+1]["id"])
            elif s >= 0.4:                      # related but changed = rephrase
                rephrase_ids.append(events[i+1]["id"])
    errs = sum(e["exit"] != 0 for e in events)
    f["error_rate"] = round(errs / n, 3)
    f["error_rephrase_rate"] = round(len(rephrase_ids) / errs, 3) if errs else 0.0
    f["support"]["error_rephrase"] = rephrase_ids
    f["support"]["error_retry"] = retry_ids

    # ---- command shape ----
    trim = [e["id"] for e in events if TRIM_RE.search(e["cmd"])]
    inter = [e["id"] for e in events if INTERACTIVE_RE.search(e["cmd"])]
    scripty = [e["id"] for e in events if SCRIPTY_RE.search(e["cmd"])]
    notfound = [e["id"] for e in events if "command not found" in e["stderr"]]
    f["frac_output_trim"] = round(len(trim) / n, 3)
    f["frac_interactive"] = round(len(inter) / n, 3)
    f["typo_rate"] = round(len(notfound) / n, 3)
    f["cmd_diversity"] = round(len({e["cmd"] for e in events}) / n, 3)
    f["support"]["output_trim"] = trim
    f["support"]["interactive"] = inter
    f["support"]["typo"] = notfound
    return f

def _pearson(xs, ys):
    if len(xs) < 3:
        return 0.0
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else 0.0

if __name__ == "__main__":
    print(json.dumps(extract(load(sys.argv[1])), indent=2))

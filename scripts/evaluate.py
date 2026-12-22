#!/usr/bin/env python3
"""
evaluate.py — run the deterministic classifier over every recorded session and
score it against the ground truth encoded in the filename prefix.

  script_*  -> Automated script or classic tool
  agent_*   -> AI agent
  sneaky_*  -> AI agent   (evasion test: it IS an agent, should still be caught)
  human_*   -> Human operator

Prints: a confusion matrix, per-class precision/recall, and a separate
"evasion" section for the sneaky_* sessions showing which signals still held.

  python scripts/evaluate.py data/sessions
"""
import glob, json, os, subprocess, sys
from collections import defaultdict

TRUTH = {"script": "Automated script or classic tool", "agent": "AI agent",
         "sneaky": "AI agent", "human": "Human operator"}
CLASSES = ["AI agent", "Automated script or classic tool", "Human operator", "Unknown"]
HERE = os.path.dirname(os.path.abspath(__file__))

def truth_of(path):
    base = os.path.basename(path)
    return TRUTH.get(base.split("_")[0])

def run(path):
    out = subprocess.run([sys.executable, os.path.join(HERE, "classify.py"), path],
                         capture_output=True, text=True)
    return json.loads(out.stdout)

def main(folder):
    paths = sorted(glob.glob(os.path.join(folder, "*.jsonl")))
    conf = defaultdict(lambda: defaultdict(int))
    rows, sneaky = [], []
    for p in paths:
        t = truth_of(p)
        if t is None:
            continue
        r = run(p)
        v = r["verdict"]
        conf[t][v] += 1
        rows.append((os.path.basename(p), t, v, r["confidence"]))
        if os.path.basename(p).startswith("sneaky"):
            held = [s["name"] for s in r["signals"] if "agent" in s["supports"].lower()]
            sneaky.append((os.path.basename(p), v, r["confidence"], held))

    print("\n=== per-session ===")
    for name, t, v, c in rows:
        mark = "OK " if v == t else ("?? " if v == "Unknown" else "XX ")
        print(f"  {mark}{name:18s} truth={t:34s} -> {v:34s} ({c})")

    print("\n=== confusion (rows=truth, cols=verdict) ===")
    hdr = [c[:14] for c in CLASSES]
    print(f"  {'':24s}" + "".join(f"{h:16s}" for h in hdr))
    for t in ["AI agent", "Automated script or classic tool", "Human operator"]:
        print(f"  {t[:22]:24s}" + "".join(f"{conf[t][c]:<16d}" for c in CLASSES))

    print("\n=== per-class precision / recall ===")
    for cls in ["AI agent", "Automated script or classic tool", "Human operator"]:
        tp = conf[cls][cls]
        fn = sum(conf[cls][c] for c in CLASSES) - tp
        fp = sum(conf[t][cls] for t in set(TRUTH.values())) - tp
        prec = tp / (tp + fp) if tp + fp else 0
        rec = tp / (tp + fn) if tp + fn else 0
        print(f"  {cls:34s} precision={prec:.2f} recall={rec:.2f}")

    if sneaky:
        print("\n=== EVASION: sneaky agents (told to act human) ===")
        caught = sum(1 for _, v, _, _ in sneaky if v == "AI agent")
        print(f"  caught as AI agent: {caught}/{len(sneaky)}")
        for name, v, c, held in sneaky:
            print(f"  {name:16s} -> {v} ({c})")
            print(f"      signals that still held: {', '.join(held) or '(none)'}")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/sessions")

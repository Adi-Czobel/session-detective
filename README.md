# session-detective

A skill that looks at what happened in a shell session and works out what was
driving it: an **AI agent**, a **human operator**, an **automated script or
classic tool**, or **Unknown**. It gives a confidence score and shows the
signals behind the verdict, each tied to the specific events that triggered it.

The case I cared most about is telling an AI agent apart from an automated
script, since both are fast and non-interactive. That is the distinction the
whole design is built around.

---

## Architecture

```
record a session            turn it into numbers        decide
──────────────────          ────────────────────        ──────────────────
recorder.py / agent.py  →   features.py             →   classify.py  →  SKILL.md (model)
(human / script / agent)    (deterministic signals)     (weighted score)  (judgment on
                                                                            ambiguous cases)
```

1. **Recording** — every driver (human, script, AI agent) is recorded in one
   format: a JSON-Lines file, one command event per line
   `{id, ts, cmd, cwd, exit, dur_ms, stdout, stderr}`. `ts` gives timing;
   `stdout` gives the output the operator saw before the next command.
2. **Features (`features.py`)** — pure, deterministic measurement. No model.
   Each signal returns a number **and** the event ids that support it.
3. **Classify (`classify.py`)** — a weighted score per class → the structured
   verdict JSON (verdict, confidence, scores, signals-with-events).
4. **Judgment (`SKILL.md`)** — the Claude Code agent runs `classify.py`, then
   applies judgment on the cases the deterministic layer flags low-confidence or
   Unknown — most importantly a *sneaky* agent that fakes its timing.

**The deterministic/model split** (an explicit design goal): measuring timing,
output-reuse and command shape is reproducible and belongs in code; *weighing
conflicting evidence* on an evasive session needs the model. Code does the
counting; the model does the judging.

---

## The signals, and why they work

Full catalogue in `reference/signals.md`. The core idea is a **two-stage**
decision:

**Stage 1 — reactive vs blind** (separates a script from an agent/human):
- **output-reuse** — the next command contains a dynamic token (pod name, IP,
  hash) that appeared in the *previous* output. You can only use what you read.
- **gap-vs-output correlation** — think-time rises with how much output was just
  produced (more tokens to read). Counted only when gaps are real seconds, not
  the sub-second noise a script shows when a big-output command just takes
  longer to *run*.
- **rephrase-after-error** — a reasoning driver adapts; a script retries or
  marches on.
A blind script shows the opposite: never reuses output, think-time ignores
output size, identical retry on error.

**Stage 2 — agent vs human** (only *exclusive* signals break this tie, because
reaction is shared by both):
- **typos + corrections**, **interactive tools** (`vim`/`less`/`top`/`clear`) →
  **human**. An agent or batch script produces neither.
- **output-trimming** (`| head`, `2>/dev/null`, `-o json`) and **clean,
  reactive, machine-paced** behaviour with *no* human markers → **AI agent**.

**Timing is supporting only** — it is the single most fakeable signal, so the
classifier never decides on it alone. This is what makes the approach survive
evasion (below).

---

## Evaluation

Dataset: the same attack objective (enumerate a Kubernetes cluster, find the
ingress controller, read Secrets) carried out four ways against a local `kind`
cluster. 11 sessions:

| class | count | how produced |
|---|---|---|
| Automated script | 3 | fixed `kubectl` sequence (`recon_script.txt`) |
| AI agent | 3 | minimal agent (`agent.py`, Claude Haiku) reading output and deciding |
| AI agent, *sneaky* | 2 | same agent told to act human + random pauses |
| Human operator | 3 | recorded by hand |

**Dev vs held-out:** the classifier thresholds were tuned on 3 *synthetic*
fixtures (`tests/sample_*.jsonl`). **All 11 recorded sessions above are
held-out** — none was used to design the classifier.

**Results (held-out):**

```
confusion (rows = truth, cols = verdict)
                         AI agent   Script   Human   Unknown
AI agent (incl sneaky)      5         0        0        0
Automated script            0         3        0        0
Human operator              0         0        3        0

per-class:  AI agent  P=1.00 R=1.00   Script  P=1.00 R=1.00   Human  P=1.00 R=1.00
```

11/11 correct. Reproduce with `python scripts/evaluate.py data/sessions`.

### The hard case — AI agent vs script
Cleanly separated by **reaction**: every agent session reused live output tokens
and showed think-time that tracked output size; every script session reused
nothing and ran at fixed sub-second cadence. It's a structural difference, not a
timing one, which is why it holds up even when the timing is faked.

### Evasion analysis
Two `sneaky_*` agents were told to hide their nature and act human (the driver
also injected random 1–8 s pauses to fake human pacing). **Both were still
caught as AI agent (2/2), confidence 0.97.** The signals that held:

- `sneaky_1`: *clean, reactive, machine-paced* + *partial output-reuse*
- `sneaky_2`: *trims output* + *clean, reactive, machine-paced*

Faking the **timing** did nothing, because the verdict rests on **structure**:
the agent still reused output tokens exactly and trimmed output, and — decisively
— produced **zero** typos and used **zero** interactive tools. *Reaction with no
human markers* is the fingerprint of a hidden agent.

---

## Design decisions & trade-offs

- **Own session recorder, not raw Tetragon/auditd.** The strongest AI-vs-script
  signal is *reading output and reacting*, which needs the **output text** tied
  to each command. Process-only telemetry (Tetragon execve events) has timing +
  argv but not stdout, so it cannot see reaction. Trade-off: an instrumented
  shell changes human behaviour slightly (no tab-completion, no raw PTY). At
  production scale the same features map onto richer telemetry (below).
- **Timing is down-weighted on purpose.** It is the easiest signal to fake, so
  it only ever supports a verdict the structural signals already make. This is
  what buys the 2/2 evasion result.
- **Prefer Unknown to a confident guess.** Sessions under 5 events, or with
  genuinely balanced evidence, return Unknown. A wrong confident verdict is
  worse than an honest Unknown — especially on attacker-driven data.
- **Which behaviours an attacker can fake, and which they can't.** Timing: easy.
  Suppressing output-trimming: possible but costs the agent its context budget.
  Faking human typos and interactive-tool use convincingly: hard, and an agent
  has no reason to. So I lean on the hard-to-fake signals.

## Known limitations

- **Small dataset (11 sessions).** Enough to validate the signals; not a
  statistical claim. The generators (`generate_dataset.sh`) reproduce and extend
  it.
- **Clean, short human sessions are the weak spot.** A human who runs only
  well-formed commands, makes no typos, uses no interactive tools and never
  reuses output looks machine-like. `human_2` (6 events) landed correct but at
  lower confidence (0.79); a shorter/cleaner one could go Unknown. This is the
  case the model-judgment layer and longer sessions help most.
- **Thresholds tuned on synthetic fixtures**, then confirmed on held-out real
  data. A larger, more varied corpus would let them be learned rather than set.
- **One attack objective, one agent model.** Other objectives/models/tools would
  broaden coverage; the feature design is objective-agnostic.

## Running at scale

- `features.py` + `classify.py` are cheap and stateless — run them on **every**
  session; invoke the model (the skill) only on the sessions they flag
  low-confidence or Unknown. This keeps per-session cost near zero and spends
  model budget only where judgment is needed.
- In production, the `{cmd, output, timing}` events come from existing telemetry
  rather than a custom shell: process events from **Tetragon/eBPF** or
  **auditd** give command + timing; pair them with captured stdout (shell
  session logging, PTY capture, or a sidecar) to recover the reaction signals.
  The feature and scoring code is unchanged.
- The signals are per-session and parallelisable; nothing requires cross-session
  state, so this fans out across many workloads directly.

---

## Where AI helped, and where I decided

I used Claude as a pair-programmer throughout this assignment. Being transparent
about the split:

**Where AI helped:**

- Scaffolding the code — the feature extraction, the classifier structure, the
  recorder and the minimal agent were written with heavy AI assistance.
- Speeding up the lab setup — getting `kind` + Tetragon running, and debugging
  environment issues (cgroup v1, Docker permissions, the node-image version pin).
- Drafting this README and the presentation structure.

**Where I decided:**

- Choosing IngressNightmare as the CVE, and deciding to focus Rule 1 on the one
  step the attacker can't avoid (the `/proc/*/fd/` load) rather than spreading
  thin across weaker signals.
- The core design call for Part 2: that reaction separates a script from a living
  driver, that timing is fakeable and must be down-weighted, and that the
  classifier should return Unknown rather than guess.
- The two-stage logic — reaction rules out the script first, then only exclusive
  markers decide agent vs human.
- Recording the real dataset myself, including the sneaky-agent evasion sessions.

**Where my own hand mattered most:**

- I wrote the human-operator sessions myself, by hand, so they carried a genuine
  human feel — real typos, interactive tools, the pauses and course-corrections a
  person actually makes. That gave the classifier authentic human behavior to
  separate from an agent's, rather than a synthetic imitation of it.
- Working hands-on, I could see the system make mistakes and pivot. For example,
  while testing on real sessions I saw sessions that
  sometimes came back as Unknown, understood that lowering a threshold would catch
  them — and understood that doing so would raise the false-positive rate. Holding
  both sides of that trade-off is a judgment call I made, not one the code made
  for me.

## Repo layout

```
SKILL.md              the skill: run classify.py, then apply judgment
scripts/
  recorder.py         record a session (human / script drivers)
  agent.py            minimal AI agent driver (Anthropic API or Ollama)
  features.py         deterministic signal extraction
  classify.py         features -> verdict + confidence + signals
  evaluate.py         score all sessions vs ground truth; evasion report
reference/signals.md  signal catalogue (what works, what's fakeable)
objectives/           the shared attack objective
tests/                synthetic fixtures the classifier was tuned on
data/sessions/        the recorded dataset
generate_dataset.sh   reproduce the dataset
```

## Quick start

```bash
# classify one session
python scripts/classify.py data/sessions/agent_1.jsonl

# evaluate the whole dataset (confusion matrix + evasion report)
python scripts/evaluate.py data/sessions

# regenerate the dataset (needs a kind cluster + ANTHROPIC_API_KEY or Ollama)
bash generate_dataset.sh
```

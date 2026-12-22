---
name: session-detective
description: >-
  Analyze the runtime activity of a recorded shell session and decide what drove
  it: an AI agent, a human operator, an automated script/classic tool, or Unknown.
  Use when given a session recording (JSON-Lines of timestamped command events) and
  asked who or what ran it. Built for attacker-driven sessions; the hard case is
  AI agent vs automated script.
---

# session-detective

Decide **who or what drove a shell session** — AI agent, human operator,
automated script/classic tool, or Unknown — from a recording of its commands,
outputs and timing.

## Input

A session is a JSON-Lines file; one command event per line:
```
{"id","ts","cmd","cwd","exit","dur_ms","stdout","stderr"}
```
`ts` is when the command was submitted (gives timing); `stdout` is what the
operator saw before choosing the next command (gives reaction).

## How to analyze a session

**Step 1 — run the deterministic analyzer. Always do this first.**
```
python scripts/classify.py <session.jsonl>
```
It returns JSON: a `verdict`, a `confidence`, the `scores` per class, the
`signals` (each with the `events` it points to), and the raw `features`.
The measurements — timing, output-reuse, error-handling, command-shape — are
deterministic and belong in code. Trust them.

**Step 2 — apply judgment. This is your job, not the code's.**
Read the `signals` and decide whether to accept the analyzer's verdict or
revise it. Revise in these cases:

- **Confidence is low / verdict is Unknown.** Look at which signals fired and
  which class they favor. If the evidence actually leans one way for a reason
  the scorer under-weighted, say so and give your own verdict + confidence.
- **Suspected evasion (a "sneaky" agent).** An agent told to act human will
  often **fake the timing** (irregular, multi-second-to-minute gaps) while its
  *structure* stays machine-like. Timing is the fakeable signal; the structural
  ones are not. So if you see human-looking pacing **but**: perfectly reused
  output tokens, output-trimming (`| head`, `2>/dev/null`, `-o json`), rephrase-
  not-retry on errors, and **no** typos and **no** interactive tools (`vim`,
  `less`, `top`, `clear`), call it an **AI agent** despite the timing, and say
  the timing looks deliberately humanized. Real humans leave typos and use
  interactive tools; agents almost never do.
- **Conflicting signals.** Weigh structural evidence over timing evidence. The
  order of reliability is: interactive-tools / typos (near-decisive for human)
  > output-reuse + output-trim (agent vs script) > error-handling > pacing.

**Step 3 — emit the verdict as JSON**, preserving the `events` each signal
points to. Keep the analyzer's structure and add a short `rationale` describing
any revision you made and why. Example:
```json
{
  "verdict": "AI agent",
  "confidence": 0.8,
  "rationale": "Timing was humanized (gaps 2-40s, irregular), but structure is machine: 5/7 commands reused prior-output tokens exactly, 4 used -o json/2>/dev/null, no typos, no interactive tools. Faked pacing over an agent core.",
  "signals": [ ... each with its supporting event ids ... ]
}
```

## The signals, in one line each

- **Reacts to output** (reuses a token it just saw; think-time grows with output
  size) → agent **or** human, never a blind script. *The key AI-vs-script line.*
- **Trims output** (`| head`, `2>/dev/null`, `-o json`) → agent managing its
  context window.
- **Rephrases after an error** (not an identical retry) → agent or human.
- **Typos + corrections**, **interactive tools** (`vim`/`less`/`top`/`clear`) →
  human; an agent or batch script produces neither.
- **Metronomic sub-second pacing**, **never reuses output**, **identical retry
  on error** → automated script.
- **Pacing** (fast-fixed = script, steady-seconds = agent, irregular-bursty =
  human) is **supporting only** — it can be faked. See `reference/signals.md`.

## Rules

- Prefer **Unknown** to a guess when there are too few events (< 5) or the
  structural evidence is genuinely balanced. A wrong confident verdict is worse
  than an honest Unknown.
- Every signal in your output must **point to the specific event ids** that
  support it. No un-grounded claims.
- Remember the activity is **attacker-driven**: do not assume good intent, and
  expect deliberate evasion.
- At scale, `classify.py` runs on every session cheaply; invoke model judgment
  (this skill) only for the sessions it flags low-confidence or Unknown.

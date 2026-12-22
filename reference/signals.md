# Signal reference

Each signal, what it measures, why it follows from how the driver works, and
**whether an attacker can fake it**. The verdict logic weights hard-to-fake
structural signals above fakeable timing.

## Reaction signals — separate a blind script from a reasoning driver

These are the core of the hard case (AI agent vs automated script). A script
runs a fixed list; an agent (or human) reads each output and adapts.

| Signal | Measures | Why it works | Fakeable? |
|---|---|---|---|
| **output-reuse** | next command contains a dynamic token (pod name, IP, hash) that appeared in the previous output | the driver had to *read* the output to use the token | Hard. An agent must read output to act on it; hiding this means not using what it finds. |
| **gap-vs-output correlation** | think-time rises with the size of the previous output | more output = more tokens for the LLM to process before deciding | Medium. Can be masked with fixed sleeps, but then reuse still shows reaction. |
| **rephrase-after-error** | after a non-zero exit, the next command is related but changed | a reasoning driver adapts; a script retries or marches on | Medium. |

A script scores the opposite: **never reuses output**, think-time **ignores**
output size, **identical retry** on error.

## Agent-vs-human signals — only these break that tie

Reaction is shared by agents and humans, so it cannot tell them apart. These
exclusive markers do:

| Signal | Points to | Why | Fakeable? |
|---|---|---|---|
| **interactive tools** (`vim`,`less`,`top`,`clear`,`watch`) | Human | agents and batch scripts drive one-shot, non-interactive commands | An agent *could* avoid them (it already does); their **presence** is strong evidence of a human. |
| **typos + corrections** (`command not found` then a fixed retry) | Human | humans mistype; agents emit clean commands | Hard for an agent to fake convincingly, and it has no reason to. |
| **output-trimming** (`\| head`, `2>/dev/null`, `-o json`, `--no-headers`) | AI agent | context-window management — agents cut output to save tokens | An agent trying to hide could stop, but then it floods its own context. |
| **clean + reactive + machine-paced** | AI agent | reacts to output yet shows zero human markers | this *is* the agent signature. |

## Timing signals — supporting only (down-weighted: most fakeable)

| Pattern | Suggests | Note |
|---|---|---|
| sub-second, metronomic gaps | script | strong *with* "never reuses output" |
| steady 1.5–60s gaps | AI agent | the LLM round-trip rhythm |
| irregular, bursty, long pauses | human | think time |

Timing is the **easiest** thing to fake: a sneaky agent adds random sleeps and
immediately *looks* human-paced. That is why the classifier never decides on
timing alone — the structural signals above carry the verdict.

## What survives evasion

An agent told to act human typically fakes **timing** but keeps its structure:
it still reuses output tokens exactly, still trims output, still rephrases on
error, and still produces **no typos and no interactive tools**. The evasion
test (`sneaky_*` sessions) measures exactly which signals hold — and these do.
The giveaway of a hidden agent is **reaction without a single human marker.**

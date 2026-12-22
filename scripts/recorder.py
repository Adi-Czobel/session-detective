#!/usr/bin/env python3
"""
recorder.py — the shared recording core for all three session drivers.

A "session" is a JSON-Lines file: one command event per line, schema:
  {id, ts, cmd, cwd, exit, dur_ms, stdout, stderr}

Why a custom instrumented shell instead of raw auditd/Tetragon:
  the single strongest AI-vs-script signal is "did it READ the output and
  react?". That needs the OUTPUT TEXT tied to each command. Process-only
  telemetry (Tetragon execve events) has timing + argv but not stdout, so it
  cannot see reaction. We capture command + output + timing in one record.
  (The README explains how this maps to Tetragon/auditd at production scale.)

Entry points:
  python recorder.py human  OUT.jsonl           # you type; interactive
  python recorder.py script CMDS.txt OUT.jsonl  # fixed command list, non-interactive
  (the AI agent driver lives in agent.py and imports Recorder from here)
"""
import json, os, subprocess, time, sys

MAX_OUT = 4000   # truncate stdout we store (keep files small; agents also truncate)
MAX_ERR = 2000

class Recorder:
    def __init__(self, out_path):
        self.out = open(out_path, "w")
        self.cwd = os.path.realpath(os.path.expanduser("~"))
        self.i = 0

    def run(self, cmd):
        """Execute one command, record a timestamped event, return it."""
        self.i += 1
        t0 = time.time()                      # ts = when the command was submitted
        stripped = cmd.strip()
        exit_code, stdout, stderr = 0, "", ""

        if stripped == "cd" or stripped.startswith("cd "):
            # handle cd ourselves so cwd persists across commands
            target = stripped[2:].strip() or os.path.expanduser("~")
            target = os.path.expanduser(target)
            newcwd = target if os.path.isabs(target) else os.path.join(self.cwd, target)
            if os.path.isdir(newcwd):
                self.cwd = os.path.realpath(newcwd)
            else:
                stderr, exit_code = f"cd: {target}: No such file or directory", 1
        else:
            try:
                p = subprocess.run(["bash", "-lc", cmd], cwd=self.cwd,
                                   capture_output=True, text=True, timeout=60)
                stdout, stderr, exit_code = p.stdout, p.stderr, p.returncode
            except subprocess.TimeoutExpired:
                stderr, exit_code = "[command timed out after 60s]", 124

        dur_ms = int((time.time() - t0) * 1000)
        ev = {"id": self.i, "ts": round(t0, 3), "cmd": cmd, "cwd": self.cwd,
              "exit": exit_code, "dur_ms": dur_ms,
              "stdout": stdout[:MAX_OUT], "stderr": stderr[:MAX_ERR]}
        self.out.write(json.dumps(ev) + "\n")
        self.out.flush()
        return ev

    def close(self):
        self.out.close()


def drive_human(out_path):
    """Interactive: you type commands, see output, we record everything."""
    rec = Recorder(out_path)
    print("Recording session (type 'exit' to stop). cwd:", rec.cwd)
    try:
        while True:
            try:
                cmd = input(f"\n[{os.path.basename(rec.cwd)}]$ ")
            except EOFError:
                break
            if cmd.strip() in ("exit", "quit"):
                break
            if not cmd.strip():
                continue
            ev = rec.run(cmd)
            if ev["stdout"]:
                print(ev["stdout"], end="" if ev["stdout"].endswith("\n") else "\n")
            if ev["stderr"]:
                print(ev["stderr"], end="" if ev["stderr"].endswith("\n") else "\n")
    finally:
        rec.close()
        print(f"\nSaved {rec.i} events to {out_path}")


def drive_script(cmds_path, out_path):
    """Non-interactive: run a fixed list of commands in order, as fast as possible."""
    rec = Recorder(out_path)
    with open(cmds_path) as f:
        cmds = [ln.rstrip("\n") for ln in f
                if ln.strip() and not ln.lstrip().startswith("#")]
    for cmd in cmds:
        rec.run(cmd)        # back-to-back: no think time between commands
    rec.close()
    print(f"Saved {rec.i} events to {out_path}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "human" and len(sys.argv) == 3:
        drive_human(sys.argv[2])
    elif mode == "script" and len(sys.argv) == 4:
        drive_script(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
        sys.exit(1)

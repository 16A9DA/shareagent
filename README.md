# shareagent

Run `shareagent <cmd>` instead of `<cmd>` and get a link. Others watch the live terminal, chat, queue prompts for the agent, and can take over as driver.

## Architecture

```
host machine                         relay                       browsers
shareagent (PTY wrapper) --WS out--> FastAPI + SQLite <--WS----- static page + xterm.js
  agent in a PTY                      append-only event log        chat, queue, people
  stdin <- approved prompts           roster, queue, driver
```

1. Wrapper (`src/shareagent/wrapper`): spawns the command in a PTY, passes keyboard and screen through, copies output to the relay, writes approved prompts into the PTY. It dials out to the relay, so it works behind NAT.
2. Relay (`relay.py`, `transport.py`, `controller.py`, `store.py`): per-session log with a strictly increasing `seq`. A client subscribes first, replays from `after=<seq>`, then tails live, dropping duplicates by seq.
3. Web page (`src/shareagent/web`): static HTML and vanilla JS, xterm.js from a CDN with integrity hashes. No build step.

Roles: the owner is the wrapper (kick, set roles, revoke, end, reclaim driver). One driver at a time decides on the queue, sends direct input, pauses delivery and can pass the seat to any online member. Members are `watch` (default), `suggest` or `cowrite`. The driver can enable auto-accept for `cowrite` members; their prompts still go through the queue.

Limits: 5 online people, 500-character messages, last 2 MB of output kept for replay.

## Design notes

- Replay: each session has an append-only log with a strictly increasing `seq`, assigned in one SQLite transaction. A client subscribes first, then reads history after `after=<seq>`, then tails live and drops anything at or below the last seq it sent, so nothing is missed or repeated. Output is trimmed to 2 MB, so replay can skip seqs; clients dedupe and never assume contiguity.
- Queue: pending items wait for a decision. Accepting appends to a send list and only its head is ever delivered, one prompt at a time, as text plus a carriage return. An idle-mode head holds back later items. A delivered prompt counts as output so back-to-back idle prompts are spaced out.
- Roles and identity: guests join as `watch`. The owner is the wrapper's token and is never a stored member. Guests hold a public id plus a private key, so seeing an id in the roster does not allow impersonation. Kicked ids stay blocked for the session.

## Install

Python 3.11+ on macOS or Linux. Windows needs WSL because the wrapper uses `pty`.

```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
```

If `import shareagent` fails right after `pip install -e .` on macOS, the editable-install `.pth` file got the `hidden` flag, which Python ignores. Run `chflags nohidden .venv/lib/python*/site-packages/*.pth`.

## Demo (three tabs)

1. Terminal A, start the relay: `uvicorn shareagent.relay:app_from_env --factory --port 8000`
2. Terminal B, share an agent: `shareagent -- python tests/fake_agent.py` (or `shareagent -- claude`). It prints an invite link and a private owner link.
3. Tab 1: open the owner link. You are owner and driver.
4. Tab 2 and 3: open the invite link, enter a name each. Both join as `watch`.
5. In tab 1 owner panel, set tab 2 to `suggest`.
6. In tab 2, open Queue, submit a prompt. In tab 3 it appears as pending but tab 3 cannot submit.
7. In tab 1, Accept (or Edit then accept). The prompt reaches the agent and everyone sees the output.
8. In tab 1, pass driver to tab 2. Tab 1 can no longer decide; Reclaim driver brings it back.
9. Kill the wrapper in terminal B. Every tab shows "host offline".

Set `SHAREAGENT_RELAY` or pass `--relay URL` if the relay is not on `http://127.0.0.1:8000`. Other overrides: `SHAREAGENT_DB`, `SHAREAGENT_MAX_MEMBERS`, `SHAREAGENT_IDLE_SECONDS`, `SHAREAGENT_RETENTION`, `SHAREAGENT_LINK_TTL`.

## Tests

```
pytest            # unit, relay, wrapper and end-to-end (tests/e2e.py)
ruff check src tests && mypy
```

## Known limitations

- No real authentication and no TLS. Run the relay behind a tunnel or reverse proxy that terminates TLS. Anyone with the invite link can join as `watch`; identity is a per-tab random key.
- Idle detection is a heuristic (3 seconds without output).
- Queued input can interleave with an agent that is mid-task.
- The relay is single-process; room state lives in memory, so a relay restart drops roster, queue and driver (the event log persists).
- Replay after output trimming can start mid escape sequence, so the first screen may look garbled until the agent redraws.
- Guest prompts cause code execution on the host's machine. That is why the default role is `watch`; raise roles only for people you trust.
- The browser UI was checked with unit tests of its state logic and by serving its assets, not in an automated real-browser run.

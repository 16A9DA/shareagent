<p align="center"><img src="src/shareagent/web/logo.svg" width="72" height="72" alt="shareagent logo"></p>

<h1 align="center">shareagent</h1>

Share a live coding-agent session through a link. Run `shareagent claude` instead of `claude`, send people the link, and they watch what the agent is doing in their browser, chat with you, and queue prompts that you approve.

## Features

- Live terminal in the browser, with replay for people who join late.
- Approval before anyone joins: you admit or deny each person.
- Roles per person: `watch`, `suggest`, `cowrite`. Change them any time.
- Prompt queue: people propose prompts, the driver accepts, edits, rejects or reorders them, and accepted prompts are sent to the agent one at a time.
- File browser and changes: a left panel shows your project files (git-ignored and secret files are hidden) and a VS Code style list of changed files with live diffs. It updates as the agent edits.
- Chat between people that never reaches the agent.
- Driver seat: one person steers at a time and can pass it to another online person. The owner can always take it back.
- Owner controls: kick people, revoke the link, end the session.
- One command: starts its own relay and a public tunnel, then starts your agent.

## Install

Python 3.11 or newer on macOS or Linux (Windows needs WSL).

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install .
```

Run `shareagent` from any folder while the environment is active, or call `.venv/bin/shareagent` by its full path.

A public link needs [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) or [ngrok](https://ngrok.com/download) on your PATH. Without either, the link works on your own machine only.

## Usage

```
cd your-project
shareagent claude
```

The command prints an invite link to share and a private owner link, then waits for you to press Enter before it starts the agent. Open the owner link in your browser. When someone opens the invite link, they appear in your Owner panel and you click Admit or Deny.

Options:

| Option | Meaning |
| --- | --- |
| `--tunnel auto\|cloudflared\|ngrok\|none` | How to make the link public (default `auto`). |
| `--public-url URL` | Use your own forwarded address in the invite link. |
| `--port N` | Local port for the built-in relay (default: any free port). |
| `--no-approval` | Let people in without approving each one. |
| `--no-files` | Do not let people browse your project files. |
| `--relay URL` | Use a separate relay instead of the built-in one. |

Everything after the agent name is passed to the agent, for example `shareagent claude --resume`.

## Security

People you admit can read your project files, except git-ignored files, `.env*`, keys and similar secrets. Use `--no-files` to turn that off. Accepted prompts run with your permissions on your machine. People join as `watch`; raise a role only for people you trust. The relay has no accounts and no TLS of its own, so use a tunnel or reverse proxy for HTTPS, and keep the owner link private.

<p align="center"><img src="src/shareagent/web/logo.svg" width="72" height="72" alt="shareagent logo"></p>

<h1 align="center">shareagent</h1>

Share a live coding-agent session through a link. Run `shareagent claude` instead of `claude`, send people the link, and they watch what the agent is doing in their browser, chat with you, and queue prompts that you approve.

## Watch

[![shareagent in 22 seconds](brag-output/brag.jpg)](https://github.com/16A9DA/shareagent/blob/main/brag-output/brag.mp4)

Select the image to play the 22 second video.

## Features

- Live terminal in the browser. Output streams as the agent works, and people who join late see everything from the start.
- Approval before anyone joins: you admit or deny each person.
- People list at the top: see who is here, change anyone between viewer and co-writer, remove people, revoke the link or end the session.
- Prompt queue, private to you and co-writers: you accept, edit or reject each prompt, or turn on automatic acceptance for a trusted co-writer. Accepted prompts are sent to the agent one at a time.
- File browser and changes: a left panel shows your project files with file icons (git-ignored and secret files are hidden) and a list of changed files with live diffs. It is view only; nobody can change your files from the page.
- Chat between people that never reaches the agent.
- Resizable side panels, with your widths remembered.
- One command: starts its own relay and a public tunnel, then starts your agent.

## Install

Get the code from [GitHub](https://github.com/16A9DA/shareagent). Python 3.11 or newer on macOS or Linux (Windows needs WSL).

```
git clone https://github.com/16A9DA/shareagent.git
cd shareagent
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

The command prints an invite link to share and a private owner link, then waits for you to press Enter before it starts the agent. Open the owner link in your browser. When someone opens the invite link, they appear in the people list at the top of the page and you click Admit or Deny.

Options:

| Option | Meaning |
| --- | --- |
| `--tunnel auto\|cloudflared\|ngrok\|none` | How to make the link public (default `auto`). |
| `--public-url URL` | Use your own forwarded address in the invite link. |
| `--port N` | Local port for the built-in relay (default: any free port). |
| `--name NAME` | Host name shown to everyone (default: your username). |
| `--no-approval` | Let people in without approving each one. |
| `--no-files` | Do not let people browse your project files. |
| `--relay URL` | Use a separate relay instead of the built-in one. |

Everything after the agent name is passed to the agent, for example `shareagent claude --resume`.

## Security

People you admit can read your project files, except git-ignored files, `.env*`, keys and similar secrets. Use `--no-files` to turn that off. Accepted prompts run with your permissions on your machine. People join as viewers; make someone a co-writer only if you trust them. The relay has no accounts and no TLS of its own, so use a tunnel or reverse proxy for HTTPS, and keep the owner link private.

## License

The source is public and free to use, but not open to modification. You may read it, run it, and share it unchanged with the license included. You may not modify it or distribute modified versions. See `LICENSE`.

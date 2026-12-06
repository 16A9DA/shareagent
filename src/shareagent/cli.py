from __future__ import annotations

import argparse
import asyncio
import dataclasses
import getpass
import importlib.metadata
import logging
import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from shareagent.config import Config
from shareagent.embedded import start_embedded
from shareagent.errors import ShareAgentError
from shareagent.tunnel import KINDS, TunnelError, resolve_kind, start_tunnel
from shareagent.wrapper.client import SessionInfo, create_session, open_link
from shareagent.wrapper.fs import FsService, Project
from shareagent.wrapper.pty_runner import PtyRunner
from shareagent.wrapper.session import raw_mode, run_session

EXIT_ERROR = 1


@dataclass
class Setup:
    relay_url: str
    info: SessionInfo
    public_url: str
    approval: bool
    tunnel_note: str
    closers: list[Callable[[], None]]


def _version() -> str:
    try:
        return importlib.metadata.version("shareagent")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _default_name() -> str:
    try:
        return " ".join(getpass.getuser().split())[:32] or "Host"
    except (KeyError, OSError):
        return "Host"


def parse_args(argv: list[str], cfg: Config) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="shareagent",
        usage="shareagent [options] COMMAND [ARGS...]",
        description="Share a live coding-agent session through a link.",
    )
    parser.add_argument("--version", action="version", version=f"shareagent {_version()}")
    parser.add_argument("--relay", help="use this relay instead of the built-in one")
    parser.add_argument(
        "--tunnel", choices=KINDS, default=os.environ.get("SHAREAGENT_TUNNEL", "auto")
    )
    parser.add_argument("--public-url", help="address to put in the invite link")
    parser.add_argument("--port", type=int, default=0, help="local port for the built-in relay")
    parser.add_argument("--name", default=_default_name(), help="host name shown to guests")
    parser.add_argument("--no-approval", action="store_true", help="admit everyone automatically")
    parser.add_argument("--no-files", action="store_true", help="do not let guests browse files")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if not args.command:
        parser.error("a command to run is required, for example: shareagent claude")
    if shutil.which(args.command[0]) is None:
        parser.error(f"command not found: {args.command[0]}")
    for url in (args.relay, args.public_url):
        if url and not url.startswith(("http://", "https://")):
            parser.error("URLs must start with http:// or https://")
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    return args


def _open_tunnel(kind: str, port: int, closers: list[Callable[[], None]]) -> tuple[str | None, str]:
    resolved = resolve_kind(kind)
    if resolved is None:
        return None, "no tunnel (install cloudflared or ngrok to share outside this machine)"
    tunnel = start_tunnel(resolved, port)
    closers.append(tunnel.stop)
    return tunnel.url, resolved


def _build_setup(args: argparse.Namespace, cfg: Config) -> Setup:
    closers: list[Callable[[], None]] = []
    if args.relay:
        info = asyncio.run(create_session(args.relay))
        public = args.public_url or args.relay
        return Setup(args.relay, info, public, cfg.require_approval, "external relay", closers)
    cfg = dataclasses.replace(
        cfg,
        require_approval=cfg.require_approval and not args.no_approval,
        host_name=args.name.strip()[:32] or cfg.host_name,
    )
    relay = start_embedded(cfg, args.port)
    closers.append(relay.stop)
    url, note = (
        (None, "custom public URL")
        if args.public_url
        else _open_tunnel(args.tunnel, relay.port, closers)
    )
    return Setup(
        relay.url,
        relay.info,
        args.public_url or url or relay.url,
        cfg.require_approval,
        note,
        closers,
    )


def _banner(setup: Setup, command: str) -> str:
    sid, info = setup.info.session_id, setup.info
    invite = f"{setup.public_url}/s/{sid}#secret={info.guest_secret}"
    public = quote(setup.public_url, safe="")
    fragment = f"owner={info.host_token}&secret={info.guest_secret}&public={public}"
    owner = f"{setup.relay_url}/s/{sid}#{fragment}"
    approval = "on, you admit each person" if setup.approval else "off, anyone with the link joins"
    return (
        f"shareagent: sharing via {setup.tunnel_note}\n"
        f"shareagent: approval {approval}\n"
        f"shareagent: invite link {invite}\n"
        f"shareagent: owner link (keep private) {owner}\n"
        f"shareagent: open the owner link in your browser, then press Enter to start {command}\n"
    )


async def _run(command: list[str], setup: Setup, files: bool, cfg: Config) -> int:
    fs = FsService(Project(Path.cwd(), cfg) if files else None, cfg)
    async with open_link(setup.relay_url, setup.info, fs) as link:
        with raw_mode(sys.stdin.fileno()):
            runner = PtyRunner(command)
            return await run_session(runner, link, sys.stdin.fileno(), sys.stdout.fileno())


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    cfg = Config.from_env()
    args = parse_args(sys.argv[1:], cfg)
    setup: Setup | None = None
    try:
        setup = _build_setup(args, cfg)
        sys.stderr.write(_banner(setup, args.command[0]))
        if sys.stdin.isatty():
            sys.stdin.readline()
        code = asyncio.run(_run(args.command, setup, not args.no_files, cfg))
    except (ShareAgentError, TunnelError, OSError, RuntimeError) as exc:
        sys.stderr.write(f"shareagent: {exc}\n")
        code = EXIT_ERROR
    finally:
        for close in setup.closers if setup else []:
            close()
    sys.exit(code)

from __future__ import annotations

import argparse
import asyncio
import logging
import shutil
import sys

from shareagent.config import Config
from shareagent.wrapper.client import create_session, open_link
from shareagent.wrapper.pty_runner import PtyRunner
from shareagent.wrapper.session import raw_mode, run_session

EXIT_USAGE = 2


def parse_args(argv: list[str], default_relay: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="shareagent", description="Share a live agent session.")
    parser.add_argument("--relay", default=default_relay, help="relay base URL")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="agent command to run")
    args = parser.parse_args(argv)
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if not args.command:
        parser.error("a command to run is required")
    if shutil.which(args.command[0]) is None:
        parser.error(f"command not found: {args.command[0]}")
    if not args.relay.startswith(("http://", "https://")):
        parser.error("relay must start with http:// or https://")
    return args


async def _run(command: list[str], relay: str) -> int:
    info = await create_session(relay)
    invite = f"{relay}/s/{info.session_id}#secret={info.guest_secret}"
    owner = f"{relay}/s/{info.session_id}#owner={info.host_token}&secret={info.guest_secret}"
    sys.stderr.write(f"shareagent: invite link {invite}\n")
    sys.stderr.write(f"shareagent: owner link (keep private) {owner}\n")
    async with open_link(relay, info) as link:
        with raw_mode(sys.stdin.fileno()):
            return await run_session(
                PtyRunner(command), link, sys.stdin.fileno(), sys.stdout.fileno()
            )


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    args = parse_args(sys.argv[1:], Config.from_env().relay_url)
    sys.exit(asyncio.run(_run(args.command, args.relay)))

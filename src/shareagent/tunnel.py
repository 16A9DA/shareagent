from __future__ import annotations

import re
import select
import shutil
import subprocess  # noqa: S404
import time
from dataclasses import dataclass

import httpx

from shareagent.errors import ShareAgentError

CLOUDFLARED_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
NGROK_API = "http://127.0.0.1:4040/api/tunnels"
TUNNEL_TIMEOUT_SECONDS = 30.0
KINDS = ("auto", "cloudflared", "ngrok", "none")


class TunnelError(ShareAgentError):
    pass


@dataclass
class Tunnel:
    url: str
    process: subprocess.Popen[bytes]

    def stop(self) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()


def parse_cloudflared_url(line: str) -> str | None:
    match = CLOUDFLARED_URL.search(line)
    return match.group(0) if match else None


# "auto" prefers cloudflared because its quick tunnels need no account.
def resolve_kind(kind: str) -> str | None:
    if kind == "none":
        return None
    if kind == "auto":
        return next((k for k in ("cloudflared", "ngrok") if shutil.which(k)), None)
    if shutil.which(kind) is None:
        raise TunnelError(f"{kind} is not installed")
    return kind


def _read_cloudflared_url(proc: subprocess.Popen[bytes], deadline: float) -> str:
    assert proc.stderr is not None  # noqa: S101
    while time.monotonic() < deadline:
        if select.select([proc.stderr], [], [], 0.2)[0]:
            line = proc.stderr.readline().decode(errors="replace")
            if not line:
                break
            url = parse_cloudflared_url(line)
            if url:
                return url
        if proc.poll() is not None:
            break
    raise TunnelError("cloudflared did not report a public URL")


def _read_ngrok_url(proc: subprocess.Popen[bytes], deadline: float) -> str:
    while time.monotonic() < deadline and proc.poll() is None:
        try:
            for tunnel in httpx.get(NGROK_API, timeout=1).json().get("tunnels", []):
                if tunnel.get("public_url", "").startswith("https://"):
                    return str(tunnel["public_url"])
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(0.3)
    raise TunnelError("ngrok did not report a public URL")


# Starts the chosen tunnel to the local relay port and waits for its public URL.
def start_tunnel(kind: str, port: int) -> Tunnel:
    target = f"http://127.0.0.1:{port}"
    commands = {
        "cloudflared": ["cloudflared", "tunnel", "--no-autoupdate", "--url", target],
        "ngrok": ["ngrok", "http", str(port), "--log", "stdout"],
    }
    proc = subprocess.Popen(  # noqa: S603
        commands[kind], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    deadline = time.monotonic() + TUNNEL_TIMEOUT_SECONDS
    try:
        read = _read_cloudflared_url if kind == "cloudflared" else _read_ngrok_url
        return Tunnel(read(proc, deadline), proc)
    except TunnelError:
        proc.terminate()
        raise

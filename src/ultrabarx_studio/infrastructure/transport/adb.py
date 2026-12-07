"""A small, bounded wrapper around ``adb`` for one Core reached over Wi-Fi.

``adb shell`` hands its arguments to a shell on the device, so every argument is quoted and
callers pass fixed commands, never text from the network or the user.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import shlex
from asyncio.subprocess import DEVNULL, PIPE, STDOUT, Process
from collections.abc import AsyncIterator, Sequence

import structlog

from ultrabarx_studio.domain.errors import TransportError

PORT = 5555
TIMEOUT = 10.0
_log = structlog.get_logger(__name__)

NOT_REACHABLE = (
    "Could not reach the Core over ADB. Check that it is awake, on this network, and that ADB "
    "over Wi-Fi is switched on (Developer options on the Core)."
)


class AdbClient:
    """Runs ``adb`` against one address."""

    def __init__(self, command: Sequence[str], address: str, port: int = PORT) -> None:
        """``command`` starts adb (normally just its path); ``address`` must be a private IPv4."""
        try:
            host = ipaddress.IPv4Address(address)
        except ValueError as exc:
            raise TransportError(f"Not a network address: {address!r}") from exc
        if not host.is_private or not 0 < port < 65536:
            raise TransportError("ADB is only used with devices on the local network.")
        self._command = list(command)
        self.target = f"{host}:{port}"

    async def connect(self, timeout: float = TIMEOUT) -> None:
        """Connect; adb reports failure in its output rather than its exit code."""
        output = await self._run(["connect", self.target], timeout)
        if f"connected to {self.target}" not in output:
            _log.info("adb_connect_failed", output=output.strip()[:200])
            raise TransportError(NOT_REACHABLE)

    async def disconnect(self, timeout: float = TIMEOUT) -> None:
        """Drop this device only; the user's adb server keeps running."""
        with contextlib.suppress(TransportError):
            await self._run(["disconnect", self.target], timeout, quiet=True)

    async def shell(self, *args: str, timeout: float = TIMEOUT) -> str:
        """Run one command on the Core and return what it printed."""
        return await self._run(self._shell_args(args), timeout)

    @contextlib.asynccontextmanager
    async def stream(self, *args: str) -> AsyncIterator[AsyncIterator[str]]:
        """Lines from a long-running command, which is stopped when the block ends."""
        process = await self._spawn(self._shell_args(args))
        try:
            yield _lines(process)
        finally:
            await _stop(process)

    def _shell_args(self, args: Sequence[str]) -> list[str]:
        return ["-s", self.target, "shell", shlex.join(args)]

    async def _spawn(self, args: Sequence[str]) -> Process:
        try:
            return await asyncio.create_subprocess_exec(
                *self._command,
                *args,
                stdin=DEVNULL,
                stdout=PIPE,
                stderr=STDOUT,
            )
        except OSError as exc:
            raise TransportError(f"Could not run adb: {exc}") from exc

    async def _run(self, args: Sequence[str], timeout: float, *, quiet: bool = False) -> str:
        process = await self._spawn(args)
        try:
            output, _ = await asyncio.wait_for(process.communicate(), timeout)
        except TimeoutError as exc:
            raise TransportError("The Core did not answer in time.") from exc
        finally:
            await _stop(process)
        text = output.decode("utf-8", errors="replace")
        if process.returncode:
            if not quiet:  # disconnecting something not connected is normal
                _log.info("adb_failed", code=process.returncode, output=text.strip()[:200])
            raise TransportError(NOT_REACHABLE)
        return text


async def _lines(process: Process) -> AsyncIterator[str]:
    stdout = process.stdout
    assert stdout is not None  # noqa: S101 - opened with a pipe
    while True:
        try:
            line = await stdout.readline()
        except ValueError:  # longer than the reader's limit: not output we understand
            continue
        if not line:
            return
        yield line.decode("utf-8", errors="replace").rstrip("\r\n")


async def _stop(process: Process) -> None:
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
    await process.wait()

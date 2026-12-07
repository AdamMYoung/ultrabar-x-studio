"""Windows: volume through the Core Audio endpoint (optional ``pycaw`` dependency)."""

from __future__ import annotations

import asyncio
from typing import Any

from ultrabarx_studio.domain.errors import ActionError
from ultrabarx_studio.infrastructure.platform.base import SubprocessPlatform


class WindowsPlatform(SubprocessPlatform):
    """URLs and programs via the shared base; volume via ``pycaw`` (install ``[windows]``)."""

    def _endpoint(self) -> Any:
        """Return the default speaker's ``IAudioEndpointVolume`` interface."""
        try:
            from ctypes import POINTER, cast

            from comtypes import CLSCTX_ALL  # ty: ignore[unresolved-import]
            from pycaw.pycaw import (  # ty: ignore[unresolved-import]
                AudioUtilities,
                IAudioEndpointVolume,
            )
        except ImportError as exc:
            raise ActionError(
                "Volume control on Windows needs the optional 'windows' extra (pycaw)."
            ) from exc
        speakers = AudioUtilities.GetSpeakers()  # pragma: no cover - needs real Windows COM
        interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(interface, POINTER(IAudioEndpointVolume))

    async def set_volume(self, percent: int, device: str = "", *, mic: bool = False) -> None:
        """Set master volume (0-100)."""
        self._default_only(device, mic, no_mic=True)
        await asyncio.to_thread(
            lambda: self._endpoint().SetMasterVolumeLevelScalar(percent / 100, None)
        )

    async def change_volume(self, step: int, device: str = "", *, mic: bool = False) -> None:
        """Step master volume."""
        self._default_only(device, mic, no_mic=True)

        def change() -> None:
            endpoint = self._endpoint()
            level = endpoint.GetMasterVolumeLevelScalar() + step / 100
            endpoint.SetMasterVolumeLevelScalar(max(0.0, min(1.0, level)), None)

        await asyncio.to_thread(change)

    async def toggle_mute(self, device: str = "", *, mic: bool = False) -> None:
        """Toggle master mute."""
        self._default_only(device, mic, no_mic=True)

        def toggle() -> None:
            endpoint = self._endpoint()
            endpoint.SetMute(0 if endpoint.GetMute() else 1, None)

        await asyncio.to_thread(toggle)

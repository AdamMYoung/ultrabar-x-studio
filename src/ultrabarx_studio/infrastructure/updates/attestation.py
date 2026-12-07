"""Check that a downloaded file was built by this project's release workflow.

``deploy.yml`` publishes a GitHub artifact attestation for every release file: a Sigstore
signature, tied to the workflow run's identity, over a statement naming the file's digest.
A checksum only shows the file matches the release; this shows who built it. Every failure,
including being unable to check, refuses the file.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from typing import Any

import httpx

from ultrabarx_studio.domain.errors import UpdateError
from ultrabarx_studio.infrastructure.updates import snappy
from ultrabarx_studio.infrastructure.updates.github import REPOSITORY

ISSUER = "https://token.actions.githubusercontent.com"
WORKFLOW = ".github/workflows/deploy.yml"
_PAYLOAD_TYPE = "application/vnd.in-toto+json"
_PREDICATE_PREFIX = "https://slsa.dev/provenance/"
_MAX_BUNDLE_BYTES = 1024 * 1024

SignatureCheck = Callable[[str, str], tuple[str, bytes]]
"""``(bundle JSON, expected signer identity) -> (payload type, payload)``; raises if invalid."""


def sigstore_check(bundle: str, identity: str) -> tuple[str, bytes]:
    """Verify a bundle's signature, certificate and transparency log entry with Sigstore."""
    from sigstore.models import Bundle
    from sigstore.verify import Verifier, policy

    return Verifier.production().verify_dsse(
        Bundle.from_json(bundle), policy.Identity(identity=identity, issuer=ISSUER)
    )


def verifier_problem() -> str | None:
    """Why this build could not verify anything, or ``None``. Uses no network."""
    try:
        from sigstore.verify import Verifier

        Verifier.production(offline=True)
    except Exception as exc:
        return f"update verification is unavailable: {exc}"
    return None


class GitHubAttestationVerifier:
    """Implements :class:`~ultrabarx_studio.domain.ports.ProvenanceVerifier`."""

    def __init__(
        self,
        repository: str = REPOSITORY,
        *,
        check: SignatureCheck = sigstore_check,
        client: httpx.AsyncClient | None = None,
        workflow: str = WORKFLOW,
    ) -> None:
        """Accept only files signed by ``workflow`` of ``repository``."""
        self._repository = repository
        self._check = check
        self._client = client
        self._workflow = workflow

    async def verify(self, digest: str, tag: str) -> None:
        """Raise :class:`UpdateError` unless release ``tag`` attests ``digest`` (SHA-256 hex)."""
        identity = f"https://github.com/{self._repository}/{self._workflow}@refs/tags/{tag}"
        await self.verify_identity(digest, identity)

    async def verify_identity(self, digest: str, identity: str) -> None:
        """Like :meth:`verify`, for an explicit signer identity."""
        reasons = []
        for bundle in await self._bundles(digest):
            try:
                kind, payload = await asyncio.to_thread(self._check, bundle, identity)
                _match(kind, payload, digest)
            except Exception as exc:
                reasons.append(str(exc) or type(exc).__name__)
            else:
                return
        raise UpdateError(f"The update's signature could not be verified: {'; '.join(reasons)}")

    async def _bundles(self, digest: str) -> list[str]:
        url = f"https://api.github.com/repos/{self._repository}/attestations/sha256:{digest}"
        client = self._client or httpx.AsyncClient()
        try:
            response = await client.get(url, headers={"Accept": "application/vnd.github+json"})
            if response.status_code == 404:
                raise UpdateError("The update is not signed, so it will not be installed.")
            if response.status_code != 200:
                raise UpdateError(f"GitHub answered {response.status_code} for the signature.")
            items = response.json()["attestations"]
            bundles = [await self._bundle(client, item) for item in items]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise UpdateError(f"Could not fetch the update's signature: {exc}") from exc
        finally:
            if self._client is None:
                await client.aclose()
        bundles = [b for b in bundles if b]
        if not bundles:
            raise UpdateError("The update is not signed, so it will not be installed.")
        return bundles

    async def _bundle(self, client: httpx.AsyncClient, item: dict[str, Any]) -> str:
        """The bundle's JSON: inline, or a Snappy file behind ``bundle_url``.

        Where it is hosted does not matter to trust: its signature is what is checked.
        """
        if item.get("bundle"):
            return json.dumps(item["bundle"])
        url = httpx.URL(item.get("bundle_url") or "")
        if url.scheme != "https":
            return ""
        data = bytearray()
        async with client.stream("GET", url) as response:
            if response.status_code != 200:
                raise UpdateError(f"The signature download answered {response.status_code}.")
            async for chunk in response.aiter_bytes():
                data += chunk
                if len(data) > _MAX_BUNDLE_BYTES:
                    raise UpdateError("The signature file is larger than allowed.")
        return snappy.decompress(bytes(data), _MAX_BUNDLE_BYTES).decode("utf-8")


def _match(kind: str, payload: bytes, digest: str) -> None:
    """The signed statement must be build provenance for exactly this file."""
    if kind != _PAYLOAD_TYPE:
        raise UpdateError(f"unexpected signed content: {kind}")
    statement = json.loads(payload)
    if not str(statement.get("predicateType", "")).startswith(_PREDICATE_PREFIX):
        raise UpdateError("the signature is not build provenance")
    if not any(s.get("digest", {}).get("sha256") == digest for s in statement.get("subject", [])):
        raise UpdateError("the signature is for a different file")

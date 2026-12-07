import json
import sys
from types import ModuleType

import httpx
import pytest
import respx

from ultrabarx_studio.domain.errors import UpdateError
from ultrabarx_studio.domain.ports import ProvenanceVerifier
from ultrabarx_studio.infrastructure.updates import (
    GitHubAttestationVerifier,
    attestation,
    snappy,
    verifier_problem,
)

DIGEST = "ab" * 32
API = f"https://api.github.com/repos/AdamMYoung/ultrabar-x-studio/attestations/sha256:{DIGEST}"
SIGNER = "https://github.com/AdamMYoung/ultrabar-x-studio/.github/workflows/deploy.yml@refs/tags/v1"
KIND = "application/vnd.in-toto+json"


def statement(digest=DIGEST, predicate="https://slsa.dev/provenance/v1"):
    subject = [{"name": "x", "digest": {"sha256": digest}}]
    return json.dumps({"predicateType": predicate, "subject": subject}).encode()


def literal(data):
    """``data`` as a one-literal Snappy block (short inputs only)."""
    assert len(data) < 128
    tag = bytes([(len(data) - 1) << 2]) if len(data) <= 60 else bytes([60 << 2, len(data) - 1])
    return bytes([len(data)]) + tag + data


class Check:
    def __init__(self, kind=KIND, payload=None, error=None):
        self.kind, self.payload, self.error = kind, payload or statement(), error
        self.calls = []

    def __call__(self, bundle, identity):
        self.calls.append((json.loads(bundle), identity))
        if self.error:
            raise self.error
        return self.kind, self.payload


@respx.mock
async def test_accepts_inline_and_linked_bundles_from_the_release_workflow():
    check = Check()
    verifier = GitHubAttestationVerifier(check=check)
    assert isinstance(verifier, ProvenanceVerifier)
    respx.get(API).respond(200, json={"attestations": [{"bundle": {"n": 1}}]})
    await verifier.verify(DIGEST, "v1")
    assert check.calls == [({"n": 1}, SIGNER)]
    link = "https://blob.example.invalid/b.json.sn"
    respx.get(API).respond(200, json={"attestations": [{"bundle": None, "bundle_url": link}]})
    respx.get(link).respond(200, content=literal(b'{"n": 2}'))
    async with httpx.AsyncClient() as client:
        await GitHubAttestationVerifier(check=check, client=client).verify(DIGEST, "v1")
    assert check.calls[-1] == ({"n": 2}, SIGNER)


@pytest.mark.parametrize(
    ("check", "message"),
    [
        (Check(error=ValueError("wrong signer")), "wrong signer"),
        (Check(kind="text/plain"), "unexpected signed content"),
        (Check(payload=statement(predicate="https://example.invalid/sbom")), "not build"),
        (Check(payload=statement(digest="cd" * 32)), "different file"),
    ],
)
@respx.mock
async def test_refuses_bad_signatures_and_statements(check, message):
    respx.get(API).respond(200, json={"attestations": [{"bundle": {"n": 1}}]})
    with pytest.raises(UpdateError, match=message):
        await GitHubAttestationVerifier(check=check).verify(DIGEST, "v1")


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (404, {}, "not signed"),
        (500, {}, "answered 500"),
        (200, {"attestations": []}, "not signed"),
        (200, {"attestations": [{"bundle_url": "http://insecure.invalid/b"}]}, "not signed"),
        (200, {"nothing": 1}, "Could not fetch"),
    ],
)
@respx.mock
async def test_refuses_when_there_is_no_usable_signature(status, body, message):
    respx.get(API).respond(status, json=body)
    with pytest.raises(UpdateError, match=message):
        await GitHubAttestationVerifier(check=Check()).verify(DIGEST, "v1")


@pytest.mark.parametrize(
    ("status", "content", "message"),
    [
        (403, b"", "download answered 403"),
        (200, b"x" * (1024 * 1024 + 1), "larger than allowed"),
        (200, b"\x05\x01", "Could not fetch"),
    ],
)
@respx.mock
async def test_refuses_a_broken_bundle_file(status, content, message):
    link = "https://blob.example.invalid/b"
    respx.get(API).respond(200, json={"attestations": [{"bundle_url": link}]})
    respx.get(link).respond(status, content=content)
    with pytest.raises(UpdateError, match=message):
        await GitHubAttestationVerifier(check=Check()).verify(DIGEST, "v1")


def test_snappy_decodes_literals_and_copies():
    assert snappy.decompress(literal(b"hello"), 100) == b"hello"
    # "ab", then a 1-byte-offset copy of 6 from offset 2 (overlapping).
    assert snappy.decompress(b"\x08\x04ab\x09\x02", 100) == b"abababab"
    # 2-byte and 4-byte offset copies.
    assert snappy.decompress(b"\x04\x04ab\x06\x02\x00", 100) == b"abab"
    assert snappy.decompress(b"\x04\x04ab\x07\x02\x00\x00\x00", 100) == b"abab"
    long = bytes(range(100))
    assert snappy.decompress(b"\x64\xf0\x63" + long, 100) == long


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff\xff\xff\xff\xff",
        b"\x05\x10ab",
        b"\x04\x04ab\x09\x09",
        b"\x01\x04ab",
        b"\x09\x04ab",
        b"\x04\x04ab\x01",
    ],
)
def test_snappy_rejects_malformed_input(data):
    with pytest.raises(ValueError, match=r"truncated|length|before|announced"):
        snappy.decompress(data, 100)


def test_snappy_enforces_the_size_limit():
    with pytest.raises(ValueError, match="larger than allowed"):
        snappy.decompress(literal(b"hello"), 4)


def test_sigstore_check_asks_for_this_identity_and_issuer(monkeypatch):
    seen = {}

    class Verifier:
        @classmethod
        def production(cls, offline=False):
            if offline and seen.get("broken"):
                raise OSError("no trust root")
            return cls()

        def verify_dsse(self, bundle, policy):
            seen["args"] = (bundle, policy)
            return KIND, b"{}"

    models, verify = ModuleType("sigstore.models"), ModuleType("sigstore.verify")
    models.Bundle = type("Bundle", (), {"from_json": staticmethod(lambda raw: f"parsed {raw}")})
    verify.Verifier = Verifier
    verify.policy = type("policy", (), {"Identity": staticmethod(lambda **kw: kw)})
    monkeypatch.setitem(sys.modules, "sigstore.models", models)
    monkeypatch.setitem(sys.modules, "sigstore.verify", verify)
    assert attestation.sigstore_check("raw", "me") == (KIND, b"{}")
    assert seen["args"] == ("parsed raw", {"identity": "me", "issuer": attestation.ISSUER})
    assert verifier_problem() is None
    seen["broken"] = True
    assert "no trust root" in verifier_problem()

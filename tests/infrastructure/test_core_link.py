"""The TLS link against a real local server with a throwaway certificate."""

import asyncio
import datetime
import json
import ssl

import pytest

from ultrabarx_studio.domain.errors import TransportError
from ultrabarx_studio.infrastructure.transport.core_link import TlsLink

x509 = pytest.importorskip("cryptography.x509")
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402


@pytest.fixture
def server_context(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    (tmp_path / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "key.pem").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "cert.pem", tmp_path / "key.pem")
    return context


async def test_frames_travel_and_the_certificate_is_pinned(server_context):
    received = []

    async def handle(reader, writer):
        while line := await reader.readline():
            received.append(json.loads(line))
            writer.write(b"junk\n" + line)
            if received[-1].get("bye"):
                break
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0, ssl=server_context)
    port = server.sockets[0].getsockname()[1]
    async with server:
        link = await TlsLink.open("127.0.0.1", port=port)
        await link.send({"act": 20})
        assert await link.receive() == {"act": 20}
        await link.send({"bye": True})
        await link.receive()
        with pytest.raises(TransportError):
            await link.receive()
        await link.close()
        await link.close()
        again = await TlsLink.open("127.0.0.1", link.fingerprint, port)
        await again.close()
        with pytest.raises(TransportError, match="certificate"):
            await TlsLink.open("127.0.0.1", "00" * 32, port)


async def test_nobody_listening():
    with pytest.raises(TransportError, match="Could not reach"):
        await TlsLink.open("127.0.0.1", port=1)

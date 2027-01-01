import asyncio
import datetime as dt
import ipaddress
import ssl
import tempfile
import unittest
from concurrent.futures import Future
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from websockets.exceptions import InvalidStatus

from relay import Relay
from room_client import RoomClient
from room_protocol import Invite

SAMPLE = {"name": "Pilot Alice", "aircraft": "Fixture aircraft", "position": [1, 2, 1000, 3, 4, 5]}


def local_tls(folder):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .sign(key, hashes.SHA256()))
    cert_path = folder / "relay.pem"
    key_path = folder / "relay.key"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert_path, key_path)
    client = ssl.create_default_context(cafile=str(cert_path))
    return server, client


@contextmanager
def local_relay(tokens, tls):
    ready = Future()

    async def serve():
        stop = asyncio.Event()
        async with Relay(tokens).listen("127.0.0.1", 0, tls) as server:
            ready.set_result((server.sockets[0].getsockname()[1], asyncio.get_running_loop(), stop))
            await stop.wait()

    def worker():
        loop = asyncio.SelectorEventLoop()
        try:
            loop.run_until_complete(serve())
        except Exception as exc:
            if not ready.done():
                ready.set_exception(exc)
            else:
                raise
        finally:
            loop.close()

    thread = Thread(target=worker, daemon=True)
    thread.start()
    port, loop, stop = ready.result(timeout=5)
    try:
        yield f"wss://127.0.0.1:{port}"
    finally:
        loop.call_soon_threadsafe(stop.set)
        thread.join(timeout=5)
        if thread.is_alive():
            raise RuntimeError("Test relay failed to stop.")


class RelayTest(unittest.TestCase):
    def test_two_clients_tls_invites_and_encryption(self):
        room = Invite.new("wss://localhost")
        other = Invite.new("wss://localhost")
        with tempfile.TemporaryDirectory() as directory:
            server_tls, client_tls = local_tls(Path(directory))
            with local_relay([room.token, other.token], server_tls) as endpoint:
                invite = Invite.parse(f"{endpoint}#{room.link().split('#', 1)[1]}")
                alice = RoomClient(invite, client_tls)
                bob = RoomClient(invite, client_tls)
                outsider = RoomClient(Invite.new(endpoint), client_tls)
                wrong_key = RoomClient(Invite(endpoint, invite.token, Fernet.generate_key()), client_tls)
                alternate = RoomClient(Invite(endpoint, other.token, other.key), client_tls)
                with self.assertRaises(InvalidStatus) as denied:
                    outsider.connect()
                self.assertEqual(denied.exception.response.status_code, 401)
                with self.assertRaises(OSError):
                    RoomClient(invite).connect()
                with alice.connect() as first, bob.connect() as second, alternate.connect() as isolated:
                    encrypted = alice.cipher.encode(SAMPLE)
                    first.send(encrypted)
                    received = second.recv(timeout=2)
                    self.assertEqual(received, encrypted)
                    self.assertNotIn(b"Pilot Alice", received)
                    self.assertIsNone(wrong_key.cipher.decode(received))
                    self.assertEqual(bob.cipher.decode(received)["position"], SAMPLE["position"])
                    self.assertIsNone(bob.cipher.decode(received))
                    self.assertIsNone(alice.cipher.decode(received))
                    with self.assertRaises(TimeoutError):
                        isolated.recv(timeout=0.2)
                    second.send(bob.cipher.encode(dict(SAMPLE, name="Pilot Bob")))
                    self.assertEqual(alice.cipher.decode(first.recv(timeout=2))["name"], "Pilot Bob")
                with alice.connect() as first, bob.connect() as second:
                    first.send(alice.cipher.encode(SAMPLE))
                    self.assertEqual(bob.cipher.decode(second.recv(timeout=2))["seq"], 1)

    def test_invites_require_wss(self):
        for invalid in ("ws://localhost", "wss://user@localhost", "wss://localhost/?key=secret"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Invite.new(invalid)

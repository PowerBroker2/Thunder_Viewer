"""Run the Thunder Viewer relay or generate a private room invite."""
import argparse
import asyncio
import hmac
import os
import re
import ssl
import subprocess
from http import HTTPStatus

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from room_client import RoomClient
from room_protocol import Invite, MAX_MESSAGE, TOKEN_RE
from websockets.exceptions import WebSocketException

ROOM_CAPACITY = 16
FRAMES_PER_SECOND = 30


class Relay:
    def __init__(self, tokens):
        tokens = tuple(tokens)
        if not 1 <= len(tokens) <= 32 or not all(TOKEN_RE.fullmatch(token) for token in tokens):
            raise ValueError("Configure 1 to 32 valid room tokens.")
        self.rooms = {token: set() for token in tokens}

    def authenticate(self, connection, request):
        headers = request.headers.get_all("Authorization")
        token = headers[0].removeprefix("Bearer ") if len(headers) == 1 else ""
        if (not headers or not headers[0].startswith("Bearer ") or
                not TOKEN_RE.fullmatch(token)):
            return connection.respond(HTTPStatus.UNAUTHORIZED, "Room authorization required.\n")
        for registered, room in self.rooms.items():
            if hmac.compare_digest(token, registered):
                connection.room = room
                return None
        return connection.respond(HTTPStatus.UNAUTHORIZED, "Room authorization required.\n")

    async def handle(self, connection):
        room = connection.room
        if len(room) >= ROOM_CAPACITY:
            await connection.close(code=1013, reason="Room full")
            return
        inbox = asyncio.Queue(maxsize=32)
        room.add(inbox)
        sender = asyncio.create_task(self.send(connection, inbox))
        clock = asyncio.get_running_loop().time
        allowance = FRAMES_PER_SECOND
        last = clock()
        try:
            async for message in connection:
                now = clock()
                allowance = min(FRAMES_PER_SECOND, allowance + (now - last) * FRAMES_PER_SECOND)
                last = now
                if not isinstance(message, bytes) or not message or allowance < 1:
                    await connection.close(code=1008, reason="Invalid traffic")
                    break
                allowance -= 1
                for peer in room:
                    if peer is inbox:
                        continue
                    if peer.full():
                        peer.get_nowait()
                    peer.put_nowait(message)
        except ConnectionClosed:
            pass
        finally:
            room.remove(inbox)
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)

    @staticmethod
    async def send(connection, inbox):
        try:
            while True:
                await asyncio.wait_for(connection.send(await inbox.get()), timeout=3)
        except (ConnectionClosed, asyncio.TimeoutError):
            await connection.close()

    def listen(self, host, port, tls):
        return serve(self.handle, host, port, ssl=tls, process_request=self.authenticate,
                     origins=[None], compression=None, max_size=MAX_MESSAGE, max_queue=16,
                     open_timeout=5, close_timeout=1)


async def run(args):
    tokens = os.environ.get("THUNDER_RELAY_ROOM_TOKENS", "").split()
    relay = Relay(tokens)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(args.cert, args.key)
    async with relay.listen(args.bind, args.port, tls):
        await asyncio.Future()


async def tunnel_endpoint(output):
    while line := await output.readline():
        match = re.search(rb"https://([a-z0-9-]+\.trycloudflare\.com)\b", line)
        if match:
            return "wss://" + match.group(1).decode("ascii")
    raise RuntimeError("Cloudflare stopped before providing a public address.")


async def wait_until_reachable(room):
    client = RoomClient(room)
    deadline = asyncio.get_running_loop().time() + 35

    def check():
        with client.connect():
            pass

    while True:
        try:
            await asyncio.to_thread(check)
            return
        except (OSError, WebSocketException):
            if asyncio.get_running_loop().time() >= deadline:
                raise RuntimeError("The public room could not be reached over trusted TLS.") from None
            await asyncio.sleep(1)


def print_disposable_invite(room):
    print(f"Public endpoint: {room.endpoint}", flush=True)
    print(f"Private invite: {room.link()}", flush=True)
    print("Share the invite privately. Press Ctrl+C to end the room.", flush=True)


async def run_disposable(executable, on_ready=print_disposable_invite):
    temporary = Invite.new("wss://localhost")
    async with Relay([temporary.token]).listen("127.0.0.1", 0, None) as server:
        port = server.sockets[0].getsockname()[1]
        tunnel = await asyncio.create_subprocess_exec(
            executable, "tunnel", "--no-autoupdate", "--protocol", "http2",
            "--url", f"http://127.0.0.1:{port}",
            stdin=subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}),
        )
        try:
            endpoint = await asyncio.wait_for(tunnel_endpoint(tunnel.stdout), timeout=45)
            room = Invite(endpoint, temporary.token, temporary.key)
            await wait_until_reachable(room)
            on_ready(room)
            while await tunnel.stdout.readline():
                pass
            raise RuntimeError(f"Cloudflare tunnel stopped (exit {await tunnel.wait()}).")
        finally:
            if tunnel.returncode is None:
                try:
                    tunnel.terminate()
                except ProcessLookupError:
                    pass
                await tunnel.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    invite = sub.add_parser("invite")
    invite.add_argument("endpoint")
    disposable = sub.add_parser("disposable", help="Host one temporary room through Cloudflare")
    disposable.add_argument("--cloudflared", default="cloudflared", help="Path to the cloudflared executable")
    server = sub.add_parser("serve")
    server.add_argument("--bind", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8443)
    server.add_argument("--cert", required=True)
    server.add_argument("--key", required=True)
    args = parser.parse_args()
    if args.command == "invite":
        room = Invite.new(args.endpoint)
        print(f"Relay token (server only): {room.token}")
        print(f"Private invite (share only with room members): {room.link()}")
    else:
        try:
            if args.command == "disposable":
                asyncio.run(run_disposable(args.cloudflared))
            else:
                asyncio.run(run(args))
        except KeyboardInterrupt:
            pass
        except (OSError, RuntimeError, ValueError, asyncio.TimeoutError) as exc:
            parser.exit(1, f"Relay could not run: {exc or 'Cloudflare did not assign a public address in time.'}\n")


if __name__ == "__main__":
    main()

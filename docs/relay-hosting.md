# Always-on private relay

A Thunder Viewer relay can run on a public host with a stable hostname and a trusted TLS certificate. Players still connect outbound by using the invite in the desktop app.

1. On a trusted computer, create an invite with `python src/relay.py invite wss://relay.example.com`. The command prints a relay token and a full private invite.
2. On the public host, configure `THUNDER_RELAY_ROOM_TOKENS` with the relay token. To serve multiple rooms, separate their tokens with spaces. Keep the full invite and its encryption key with the players.
3. Install the project's Python dependencies on the relay host. Start the relay with a trusted certificate chain and its private key. The example listens on TCP 443. Allow that port on the relay host.
4. Share the full invite privately. In Thunder Viewer, paste it into **Private room** and select **Join room**. Select **Start recording** to send local flight telemetry.

```text
python src/relay.py serve --bind 0.0.0.0 --port 443 --cert fullchain.pem --key privkey.pem
```

The relay can see connection timing and encrypted message sizes. The viewers decrypt telemetry and save received tracks under `remote` in their selected ACMI folder. Anyone with the full invite can read a room's telemetry. To revoke an invite, generate a replacement, remove the old relay token, and restart the relay.

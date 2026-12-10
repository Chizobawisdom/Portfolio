# Standalone OPC UA Server & Client

A Python demo that publishes simulated temperature and counter readings over OPC UA. An independent client subscribes to both values, logs their timestamps and quality status, and reconnects automatically after a server restart.

## How it works

```text
Simulated device → OPC UA server → OPC UA subscription → Client console
```

The server exposes `Temperature` and `Counter` under `MyObject`. The client resolves the namespace, finds both variables, and subscribes to changes with a requested publishing interval of 500 ms.

Each notification prints the value, its OPC UA quality status, and its source timestamp. If the source timestamp is unavailable, the client displays the server timestamp and labels it accordingly.

## Run locally

From the project directory, set up the Python environment in PowerShell.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Place the matching certificate and key for each application beside the scripts.

| Application | Certificate | Private key | Application URI |
|---|---|---|---|
| Server | `server_cert.pem` | `server_key.pem` | `urn:opcua-demo:server` |
| Client | `client_cert.pem` | `client_key.pem` | `urn:opcua-demo:client` |

The server listens on `opc.tcp://localhost:4840/freeopcua/server/`. Its certificate should cover `localhost`, and each certificate’s Subject Alternative Name should include its application URI. The client loads the server certificate and connects using `Basic256Sha256` in `SignAndEncrypt` mode. Keep the private keys local.

Start the server in one terminal and the client in a second terminal using the same virtual environment.

```powershell
# Server terminal
python server.py

# Client terminal
python client.py
```

## Demo 1 · Device pause and recovery

The simulated device publishes eight updates, roughly one second apart, then pauses for five seconds. At the start of the pause, the server publishes the last readings with `UncertainNoCommunicationLastUsableValue`. The subscription reports the quality change even though the values stay the same. The first fresh readings after the pause restore `Good` quality on the same connection.

Example log sequence for the counter:

```text
2026-12-10T14:32:18.407+00:00 (source) | Counter: 8 | quality=Good
2026-12-10T14:32:19.407+00:00 (source) | Counter: 8 | quality=UncertainNoCommunicationLastUsableValue
2026-12-10T14:32:24.407+00:00 (source) | Counter: 9 | quality=Good
```

The timestamp on the `Uncertain` update marks the quality transition. The value is the last good reading.

## Demo 2 · Server restart and reconnect

1. Start both processes and wait for temperature and counter updates.
2. Stop the server with Ctrl+C while leaving the client running.
3. Restart the server with `python .\server.py`.
4. Watch the original client window for fresh updates from both variables.

The client uses `asyncua` automatic reconnect with a five-second cap on the delay between retry attempts. After the server returns, the client re-establishes the connection and attempts to restore its subscription. The simulated counter starts again from zero when the server restarts, so a lower counter value is expected.

# Sentinel / AeroLink protocol (current state)

## Radio packets (application level, carried inside AT+SEND)

| Packet | Format | Example |
| --- | --- | --- |
| Message | `MSG|<id>|<text>` | `MSG|8|HELLO` |
| Acknowledgement | `ACK|<id>` | `ACK|8` |

- `id` is 1..9999 and wraps. It restarts at 1 after a reboot (known limitation).
- The packet is at most 240 bytes. `main.py` refuses longer messages.
- The ACK is sent back to the sender of the `MSG` and echoes its `id`.
- A `MSG` with the same (sender, id) as the previous one is a duplicate:
  it is not shown again, but it is ACKed again.

## RYLR998 AT interface (module <-> ESP32, UART2 115200 8N1)

| Direction | Line |
| --- | --- |
| ESP32 -> module | `AT+ADDRESS=<n>` / `AT+NETWORKID=<n>` (sent at boot) |
| ESP32 -> module | `AT+SEND=<dest>,<byte length>,<payload>` |
| module -> ESP32 | `+OK` or `+ERR=<code>` after a command |
| module -> ESP32 | `+RCV=<sender>,<byte length>,<payload>,<RSSI>,<SNR>` |

The payload is cut out with the length field (in bytes), so commas inside a
message are safe.

## Node addressing

Each node derives its radio address (1..65535) from the ESP32 MAC address.
The same `main.py` is flashed on every node; no per-node build flags.

## USB console (current)

| Input | Effect |
| --- | --- |
| digits only, or `TO|<n>` | Select the recipient address |
| `INFO` | Show this node's address and the recipient |
| anything else | Queue it as a message to the recipient |

## Planned structured USB protocol (for the mobile app)

One line per message; debug output is separate and prefixed `DBG|`.

    Phone -> node:  INFO | SEND|ref|dest|text | SOS|ref|lat|lon
    Node -> phone:  EVT|READY|addr | EVT|QUEUED|ref|id | EVT|SENT|ref
                    EVT|DELIVERED|ref|retries|rssi|snr | EVT|FAILED|ref|reason
                    EVT|RX|src|id|rssi|snr|text        | DBG|...

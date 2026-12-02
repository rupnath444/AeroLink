# What to do after the port works

## 1. Prove parity on hardware
Finish the hardware checklist in README.md. Do not add features until both nodes pass it.
On macOS, identify each ESP32 serial port with `ls /dev/cu.*` and use its
`/dev/cu.*` path when running `mpremote` (see README.md).

## 2. Radio settings and legality (do before any range test)
- Run `tools/radio_check.py` and note `AT+BAND?` and `AT+PARAMETER?`.
- The firmware never sets the band. India's short-range band is 865-867 MHz;
  915 MHz is not valid there. Check whether your RYLR998 accepts
  `AT+BAND=866500000` (see its datasheet). If it does, add it to `configure_radio()`.
- Set `AT+PARAMETER` explicitly in firmware so results are reproducible.
- Verify TX power (`AT+CRFOP`) against WPC/DoT limits.

## 3. Fix the known bugs (small, one at a time)
1. Persistent message IDs using `esp32.NVS` (save every N messages, restart at saved+N).
2. Circular duplicate history of (sender, id), 16-32 entries.
3. Interpret `+OK` / `+ERR` after `AT+SEND` and report the reason on failure.
4. Check that an `AT+SEND` response arrives before starting the ACK timer.

## 4. Structured USB protocol (needed for the Android app)
One line per message. Keep debug output separate:

    Phone -> node:  INFO | SEND|ref|dest|text | SOS|ref|lat|lon
    Node -> phone:  EVT|READY|addr | EVT|QUEUED|ref|id | EVT|SENT|ref
                    EVT|DELIVERED|ref|retries|rssi|snr | EVT|FAILED|ref|reason
                    EVT|RX|src|id|rssi|snr|text        | DBG|...

Replace the console banner and panels with `DBG|` lines. Put the protocol code in `src/protocol/`, the queue in `src/queue/`, and the radio driver in `src/radio/`; `tools/deploy.py` copies those folders to the board. Document it in `docs/protocol/PROTOCOL.md`.

## 5. Packet header for V2
Before relay/SOS: version, type, flags, origin, destination, sequence, TTL.

## 6. Metrics
Log queued/sent/delivered timestamps, retries and RSSI per message from now on,
so PDR and latency results exist when you do range tests.

## 7. Android app
The `mobile/` folder is already laid out for it (data, maps, screens, transport). Kotlin + usb-serial-for-android (CP210x, vendor ID 0x10C4), Room database,
foreground service for SOS alerts. Keep the app tolerant of non-`EVT|` lines.

## 8. Security
Decide the crypto design before freezing the packet header. If you want
AES-GCM / authenticated encryption, do that part in C++ firmware.

## 9. Report and demo
Range tests, packet-loss tests, retry statistics, architecture diagrams.

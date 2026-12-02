# Sentinel (AeroLink) -- Python edition

Two or more separate ESP32 devices, each with its own RYLR998 LoRa module.
The modules talk to each other over radio; they are never wired to each
other. This Python edition replaces `src/main.cpp` with `src/main.py`, which
runs on the MicroPython runtime. The radio packets are identical to the C++
firmware, so a Python node and a C++ node can talk to each other.

## Project layout

| Path | Purpose |
| --- | --- |
| `src/main.py` | Node firmware (runs on boot) |
| `src/{discovery,mesh,protocol,queue,radio}/` | Empty module folders for later (same plan as the C++ project) |
| `lib/` | Extra MicroPython-compatible libraries (copied to `/lib` on the board) |
| `test/` | PC-only simulation tests (no hardware) |
| `tools/` | `deploy.py`, `radio_check.py`, `flash.md` |
| `docs/protocol/` | Packet and USB protocol notes |
| `mobile/` | Reserved for the phone app (data, maps, screens, transport) |
| `reference_cpp/` | Your original `main.cpp` and `platformio.ini`, kept for comparison |

Not used here: PlatformIO (`platformio.ini`, `include/`). Delete `reference_cpp/` if you do not need it.

## Nodes and addresses

There are no per-node builds. Put the same `main.py` on every ESP32. Each node
derives its own radio address (1..65535) from its MAC address, shown at start
and by the `INFO` command. You choose the recipient at run time.

## Wiring for each ESP32

| ESP32 | RYLR998 |
| --- | --- |
| GPIO17 (UART2 TX) | RXD |
| GPIO16 (UART2 RX) | TXD |
| GND | GND |
| 3V3 | VDD (10 uF + 100 nF capacitors close to the module) |

The firmware uses UART2 at 115200 baud. Connect TX to RX and RX to TX; do not
connect TX to TX. Never apply 5 V to the module or to an ESP32 GPIO.

| ESP32 pin | Function |
| --- | --- |
| GPIO32 | Red LED (sending) |
| GPIO33 | Green LED (message received) |
| GPIO25 | Yellow LED (delivered) |
| GPIO18 / 19 / 21 / 22 | Buttons 1-4 to GND (internal pull-ups) |

Use current-limiting resistors (220-330 ohm) for the LEDs.

## Setup (once)

Run these commands from the repository root. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first if needed.

On Windows Command Prompt:

    uv venv
    .venv\Scripts\activate
    uv pip install -r requirements.txt

On macOS/Linux:

    uv venv
    source .venv/bin/activate
    uv pip install -r requirements.txt

Run the PC-only simulation tests from the repository root; every output line
should end in `ok`. On Windows:

    python test/test_node.py

With the virtual environment activated, run on macOS/Linux:

    python3 test/test_node.py

Flash MicroPython onto each ESP32 using the steps in [tools/flash.md](tools/flash.md).
Then check the radio. On Windows, replace `COM5` with the board's serial port:

    python -m mpremote connect COM5 run tools/radio_check.py

On macOS, first find the board's port with `ls /dev/cu.*`, then use that
`/dev/cu.*` path (for example `/dev/cu.usbserial-0001`):

    python3 -m mpremote connect /dev/cu.usbserial-0001 run tools/radio_check.py

You should see `+OK` for `AT`. If not, check the radio wiring and port.

## Run and upload

Run these commands from the repository root with the virtual environment
activated. Replace `COM5` on Windows or `/dev/cu.usbserial-0001` on macOS with
the port for your board. On Linux, the port is commonly `/dev/ttyUSB0` or
`/dev/ttyACM0`.

On Windows, try it without installing:

    python -m mpremote connect COM5 run src/main.py

With the virtual environment activated, run on macOS using your board's port:

    python3 -m mpremote connect /dev/cu.usbserial-0001 run src/main.py

Install it so it starts on every boot. On Windows:

    python tools/deploy.py COM5

On macOS:

    python3 tools/deploy.py /dev/cu.usbserial-0001


Avoid Ctrl-D while the app is running: it soft-reboots the board, which
automatically starts `main.py` again. Ctrl-X exits mpremote. On Windows:

    python -m mpremote connect COM5 repl

On macOS:

    python3 -m mpremote connect /dev/cu.usbserial-0001 repl

Open the console of the same node. `mpremote run src/main.py` displays output
but does not forward keyboard input to the script. Use the REPL for interactive
input. Connecting with `repl` interrupts a running program with Ctrl-C and
shows the MicroPython `>>>` prompt. The app prints a restart command when
stopped this way. At the prompt, run the installed startup script with:

    exec(open("main.py").read())

For two boards connected to one Mac, identify each port separately (for
example `/dev/cu.usbserial-0001` and `/dev/cu.usbserial-0002`).

## Using it

1. Note each node's address (`INFO`).
2. On node A, type node B's address (digits only, or `TO|<address>`) and press Enter.
3. Type a message and press Enter. Node B shows it and sends an ACK; node A
   prints `MESSAGE DELIVERED`. A button press sends its fixed text the same way.

## Hardware test checklist

- [ ] `INFO` address equals the address the C++ firmware gave for the same board
- [ ] A -> B and B -> A
- [ ] Red while sending, green on receive, yellow on delivery
- [ ] Retry: cover the antenna or unplug the peer; Retry 1/3 .. 3/3, then FAILED
- [ ] Lost ACK shows DUPLICATE once and the message is not shown twice
- [ ] 4 quick messages arrive in order
- [ ] A message with commas arrives intact; a Bengali/Hindi message arrives intact
- [ ] Buttons 1-4 each send their text
- [ ] Python firmware node <-> C++ node works in both directions (same `NETWORK_ID`, 10)

## Known limitations (carried over from the C++ version)

- Message IDs restart at 1 after a reboot.
- Duplicate history remembers only the last sender and ID.
- Routine `+OK` replies from the radio are suppressed; `+ERR` replies are
  printed but not interpreted.
- A line made only of digits is always a recipient address, never a message.
- Buttons send fixed text.
- The frequency band and spreading parameters are not set (see `NEXT_STEPS.md`).

## MicroPython notes

- The USB port is also the MicroPython console, so you will see its boot banner.
  Bytes 0x03 and 0x04 interrupt or reboot the program.
- MicroPython has no AES-GCM in its standard crypto module; plan authenticated
  encryption in C++ firmware.
- Only the logic is tested (in simulation). Hardware is tested by the checklist above.

What to do next: see `NEXT_STEPS.md`.

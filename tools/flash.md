# Flashing MicroPython

Follow these steps to install or update MicroPython on an ESP32 board. Erasing flash removes the board's existing program and data, so erase it only when needed.

## 1. Install uv

If uv is not installed, follow the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/). Open a new terminal after installation, then check that uv is available:

    uv --version

## 2. Install esptool with uv

Install esptool as a command-line tool:

    uv tool install esptool

Check that it is available:

    esptool version

On macOS, if `esptool` is not recognized, add uv's tool directory to the
current zsh session:

    export PATH="$HOME/.local/bin:$PATH"

To keep this change for future terminals, add that line to `~/.zshrc` and run
`source ~/.zshrc`. Alternatively, run `uv tool update-shell` and open a new
terminal.

## 3. Download the firmware

1. Open the [MicroPython ESP32 downloads](https://micropython.org/download/).
2. Select the firmware page for your exact board/chip. For a standard ESP32 board, use [ESP32_GENERIC](https://micropython.org/download/ESP32_GENERIC/).
3. Download the latest stable `.bin` firmware file and note its full path. The file name will look similar to `ESP32_GENERIC-xxxx.bin`.

Do not use a firmware image for a different ESP32 variant.

## 4. Connect the board and identify its serial port

Connect the ESP32 to your computer with a USB data cable. Close any serial monitor or other program that is using the board's port.

Find the port assigned to the board:

- Windows: look in Device Manager for a port such as `COM5`.
- Linux: commonly `/dev/ttyUSB0` or `/dev/ttyACM0`.
- macOS: run `ls /dev/cu.*` before and after connecting the board, then use
  the new `/dev/cu.*` entry (commonly `/dev/cu.usbserial-*` or
  `/dev/cu.usbmodem*`). For example: `/dev/cu.usbserial-0001`.

In the commands below, replace `PORTNAME` with the port for your board. On Windows, use a name such as `COM5`; on macOS, use the full `/dev/cu.*` path.

## 5. Erase flash (first installation only)

If this is the first time installing MicroPython on this board, erase its flash:

    esptool --chip esp32 --port PORTNAME erase-flash

For example, on Windows:

    esptool --chip esp32 --port COM5 erase-flash

For example, on macOS:

    esptool --chip esp32 --port /dev/cu.usbserial-0001 erase-flash

This erases the entire flash, including any existing program and stored data. You can usually skip this step when updating an existing MicroPython installation.

## 6. Flash the firmware

Write the downloaded firmware at address `0x1000`. Replace the port and firmware path with your own:

    esptool --chip esp32 --port PORTNAME --baud 460800 write-flash 0x1000 "PATH\TO\ESP32_GENERIC-xxxx.bin"

Example on Windows:

    esptool --chip esp32 --port COM5 --baud 460800 write-flash 0x1000 "C:\Users\YourName\Downloads\ESP32_GENERIC-xxxx.bin"

Example on macOS (replace the port and file name with yours):

    esptool --chip esp32 --port /dev/cu.usbserial-0001 --baud 460800 write-flash 0x1000 "$HOME/Downloads/ESP32_GENERIC-xxxx.bin"

Wait for esptool to report that flashing completed. It will normally reset the board when finished, and the board will start running MicroPython.

## Troubleshooting

- **Cannot connect:** Serial communication must work and the ESP32 must be in download mode. The board may enter download mode automatically. Otherwise, hold the **BOOT** button while the command starts.
- **Wrong or unavailable port:** Confirm the board's port, close programs using it, and replace `PORTNAME` in the command.
- **Flashing fails partway through:** Retry the write command without `--baud 460800` to use the slower default speed.
- **Command not found:** Reopen the terminal after installing esptool. On macOS, add `$HOME/.local/bin` to your `PATH` as described above.

For more help, see the [MicroPython ESP32 installation troubleshooting guide](https://docs.micropython.org/en/latest/esp32/tutorial/intro.html#troubleshooting-installation-problems) and the [esptool documentation](https://docs.espressif.com/projects/esptool/en/latest/esp32/).

## Return to the C++ firmware

To go back to the C++ firmware, open `reference_cpp/` in PlatformIO and upload it again (copy `main.cpp` to `src/` of a PlatformIO project).

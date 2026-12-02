# Run on the ESP32 (does not need to be saved on it):
# Windows:
#   python -m mpremote connect COM5 run tools/radio_check.py
# macOS/Linux:
#   python3 -m mpremote connect /dev/ttyUSB0 run tools/radio_check.py
# Expected output: b'+OK\r\n' for AT, then the module's address/network id.
from machine import UART
import time

u = UART(2, baudrate=115200, tx=17, rx=16)
for cmd in (b"AT", b"AT+ADDRESS?", b"AT+NETWORKID?", b"AT+BAND?", b"AT+PARAMETER?"):
    u.write(cmd + b"\r\n")
    time.sleep_ms(300)
    print(cmd, "->", u.read())

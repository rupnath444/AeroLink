# AeroLink universal node -- MicroPython port of main.cpp
# Target: ESP32 (ESP32_GENERIC build of MicroPython) + RYLR998 on UART2.
# Wire protocol is identical to the C++ firmware (MSG|id|text, ACK|id),
# so a MicroPython node and a C++ node can talk to each other.

import sys
import time
import select
from machine import Pin, UART, unique_id

# ---------------------------------------------------------------- config
NETWORK_ID = 10
LORA_RX = 16                      # ESP32 RX  <- RYLR998 TXD
LORA_TX = 17                      # ESP32 TX  -> RYLR998 RXD
RED_LED, GREEN_LED, YELLOW_LED = 32, 33, 25
BUTTON_PINS = (18, 19, 21, 22)    # to GND, internal pull-up
MAX_RETRIES = 3
ACK_TIMEOUT = 3000                # ms
MAX_LORA_RESPONSE_LENGTH = 512
MAX_RADIO_PAYLOAD_LENGTH = 240    # bytes
LED_FLASH_TIME = 500              # ms
DEBOUNCE_TIME = 50                # ms
QUEUE_SIZE = 8


# ---------------------------------------------------------------- helpers
def radio_address_from_mac(mac_bytes):
    """Same folding as radioAddressFromEfuseMac() in main.cpp.
    Arduino's ESP.getEfuseMac() packs mac[0] into the lowest byte, so we
    read the bytes little-endian to get the same 1..65535 address."""
    mac = int.from_bytes(mac_bytes, "little")
    folded = ((mac & 0xFFFFFFFF) ^ ((mac >> 16) & 0xFFFFFFFF)
              ^ ((mac >> 32) & 0xFFFFFFFF))
    return (folded % 65535) + 1


def to_int(data, default=0):
    """Forgiving int(): like Arduino String.toInt() (junk -> default)."""
    try:
        return int(data)
    except (ValueError, TypeError):
        return default


def is_digits(data):
    return len(data) > 0 and all(48 <= b <= 57 for b in data)


def parse_rcv(line):
    """Parse b'+RCV=<addr>,<len>,<payload>,<rssi>,<snr>'.
    The payload is cut out using the length field (in BYTES), so commas
    inside the message are safe. Returns (sender, payload, rssi, snr)
    or None if the line is malformed."""
    if not line.startswith(b"+RCV="):
        return None
    data = line[5:]
    c1 = data.find(b",")
    if c1 == -1:
        return None
    c2 = data.find(b",", c1 + 1)
    if c2 == -1:
        return None
    length_b = data[c1 + 1:c2]
    if len(length_b) > 3 or not is_digits(length_b):
        return None
    n = int(length_b)
    if n > MAX_RADIO_PAYLOAD_LENGTH:
        return None
    start = c2 + 1
    end = start + n
    if end >= len(data) or data[end:end + 1] != b",":
        return None
    payload = data[start:end]
    rest = data[end + 1:]
    c3 = rest.find(b",")
    if c3 == -1:
        return None
    sender = to_int(data[:c1], -1)
    return sender, payload, rest[:c3].decode(), rest[c3 + 1:].decode()


def text(data):
    try:
        return data.decode("utf-8")
    except Exception:
        return str(data)


# ---------------------------------------------------------------- node
class Node:
    def __init__(self, uart, leds, buttons, my_address):
        self.uart = uart
        self.red, self.green, self.yellow = leds
        self.buttons = buttons
        self.my_address = my_address
        self.destination = -1

        # queue (FIFO, one active transmission at a time)
        self.queue = []                 # items: (id, destination, message)
        self.next_id = 0

        # active message
        self.waiting_for_ack = False
        self.active_id = -1
        self.active_dest = -1
        self.active_msg = ""
        self.retry_count = 0
        self.send_time = 0

        # duplicate protection (still only the last one, like the C++ code)
        self.last_sender = -1
        self.last_id = -1

        # radio line buffer
        self.rx_buf = bytearray()
        self.discarding = False

        # LED timers
        self.green_start = 0
        self.yellow_start = 0
        self.green_on = False
        self.yellow_on = False

        # buttons
        self.last_state = [1] * len(buttons)
        self.last_time = [0] * len(buttons)

        # console line
        self.console = bytearray()

    # ----------------------------------------------------------- setup
    def configure_radio(self):
        self.uart.write(("AT+ADDRESS=%d\r\n" % self.my_address).encode())
        time.sleep_ms(200)
        self.uart.write(("AT+NETWORKID=%d\r\n" % NETWORK_ID).encode())
        time.sleep_ms(200)

    def banner(self):
        print("================================")
        print("   LoRa Messaging System")
        print("       UNIVERSAL NODE")
        print("================================")
        print("My Address:", self.my_address)
        print("Type the recipient's radio address using digits only.")
        print("Then type a message on the next line.")
        print("Ready.")

    # ----------------------------------------------------------- queue
    def queue_message(self, message):
        if self.destination < 1 or self.destination > 65535:
            print("Enter the recipient's radio address before sending.")
            return False
        if self.destination == self.my_address:
            print("Cannot send a message to this node's own address.")
            return False
        # Addition vs main.cpp: refuse payloads the radio would reject.
        if len(("MSG|9999|" + message).encode()) > MAX_RADIO_PAYLOAD_LENGTH:
            print("Message too long for one LoRa packet.")
            return False
        if len(self.queue) >= QUEUE_SIZE:
            print()
            print("================================")
            print("         QUEUE FULL")
            print("================================")
            print()
            print("Message was NOT added.")
            print("================================")
            print()
            return False

        self.next_id += 1
        if self.next_id > 9999:
            self.next_id = 1
        self.queue.append((self.next_id, self.destination, message))

        print()
        print("================================")
        print("        MESSAGE QUEUED")
        print("================================")
        print("Message ID:", self.next_id)
        print("Message:", message)
        print("Queue Size: %d/%d" % (len(self.queue), QUEUE_SIZE))
        print("================================")
        print()

        if not self.waiting_for_ack:
            self.start_next_message()
        return True

    def start_next_message(self):
        if not self.queue:
            self.waiting_for_ack = False
            self.red.value(0)
            return
        if self.waiting_for_ack:
            return
        self.active_id, self.active_dest, self.active_msg = self.queue[0]
        self.retry_count = 0
        self.waiting_for_ack = True
        self.red.value(1)                      # RED = transmitting
        print()
        print("================================")
        print("        SENDING MESSAGE")
        print("================================")
        print("Message ID:", self.active_id)
        print("To:", self.active_dest)
        print("Message:", self.active_msg)
        print("Queue Remaining:", len(self.queue))
        print("================================")
        print()
        self.send_active_message()

    def send_active_message(self):
        payload = ("MSG|%d|%s" % (self.active_id, self.active_msg)).encode()
        head = ("AT+SEND=%d,%d," % (self.active_dest, len(payload))).encode()
        print()
        print("Sending:", text(head + payload))
        self.uart.write(head + payload + b"\r\n")
        self.send_time = time.ticks_ms()

    def remove_current_message(self):
        if self.queue:
            self.queue.pop(0)
        self.active_id = -1
        self.active_dest = -1
        self.active_msg = ""
        self.retry_count = 0

    def send_ack(self, destination, id_text):
        payload = b"ACK|" + id_text
        head = ("AT+SEND=%d,%d," % (destination, len(payload))).encode()
        print()
        print("Sending ACK:", text(head + payload))
        self.uart.write(head + payload + b"\r\n")

    # ----------------------------------------------------------- radio RX
    def poll_radio(self):
        data = self.uart.read()                # bytes or None, non-blocking
        if not data:
            return
        for b in data:
            if b == 10:                        # '\n'
                if not self.discarding and len(self.rx_buf) > 0:
                    self.process_radio_line(bytes(self.rx_buf))
                self.rx_buf = bytearray()
                self.discarding = False
            elif not self.discarding:
                if len(self.rx_buf) < MAX_LORA_RESPONSE_LENGTH:
                    self.rx_buf.append(b)
                else:
                    self.rx_buf = bytearray()
                    self.discarding = True
                    print("Oversized LoRa response discarded.")

    def process_radio_line(self, line):
        line = line.strip()
        if not line:
            return
        if line.startswith(b"+RCV="):
            self.handle_rcv(line)
            return
        if line == b"+OK":
            return
        print("RYLR:", text(line))

    def handle_rcv(self, line):
        parsed = parse_rcv(line)
        if parsed is None:
            return
        sender, payload, rssi, snr = parsed

        # ---- ACK
        if payload.startswith(b"ACK|"):
            rid = to_int(payload[4:], -2)
            if (self.waiting_for_ack and rid == self.active_id
                    and sender == self.active_dest):
                print()
                print("*************** MESSAGE DELIVERED ***************")
                print("ID: %d | Recipient: %d | RSSI: %s dBm | SNR: %s"
                      % (rid, sender, rssi, snr))
                print()
                self.waiting_for_ack = False
                self.red.value(0)
                self.yellow.value(1)           # YELLOW = delivered
                self.yellow_start = time.ticks_ms()
                self.yellow_on = True
                self.remove_current_message()
                self.start_next_message()
            return

        # ---- normal message
        if payload.startswith(b"MSG|"):
            content = payload[4:]
            sep = content.find(b"|")
            if sep == -1:
                print("Invalid MSG packet.")
                return
            id_text = content[:sep]
            body = content[sep + 1:]
            rid = to_int(id_text)

            if sender == self.last_sender and rid == self.last_id:
                print()
                print("================================")
                print("       DUPLICATE MESSAGE")
                print("================================")
                print("From:", sender)
                print("Message ID:", rid)
                print("Message will NOT be displayed again.")
                print("Sending ACK again...")
                print("================================")
                print()
                self.send_ack(sender, id_text)
                return

            self.last_sender = sender
            self.last_id = rid

            body_text = text(body)
            self.print_message_panel("INCOMING MESSAGE", body_text)
            print("DETAILS")
            print("From: %d | ID: %s" % (sender, text(id_text)))
            print("RSSI: %s dBm | SNR: %s" % (rssi, snr))
            print()

            self.green.value(1)                # GREEN = received
            self.green_start = time.ticks_ms()
            self.green_on = True
            self.send_ack(sender, id_text)

    # ----------------------------------------------------------- timers
    def poll_timers(self):
        now = time.ticks_ms()
        if (self.waiting_for_ack
                and time.ticks_diff(now, self.send_time) >= ACK_TIMEOUT):
            if self.retry_count < MAX_RETRIES:
                self.retry_count += 1
                print("\nACK timeout. Retry %d/%d"
                      % (self.retry_count, MAX_RETRIES))
                self.send_active_message()
            else:
                print()
                print("================================")
                print("       DELIVERY FAILED")
                print("================================")
                print("Message ID:", self.active_id)
                print("Message:", self.active_msg)
                print("================================")
                print()
                self.red.value(0)
                self.waiting_for_ack = False
                self.remove_current_message()
                self.start_next_message()
        if (self.green_on
                and time.ticks_diff(now, self.green_start) >= LED_FLASH_TIME):
            self.green.value(0)
            self.green_on = False
        if (self.yellow_on
                and time.ticks_diff(now, self.yellow_start) >= LED_FLASH_TIME):
            self.yellow.value(0)
            self.yellow_on = False

    # ----------------------------------------------------------- buttons
    def poll_buttons(self):
        now = time.ticks_ms()
        for i, pin in enumerate(self.buttons):
            state = pin.value()
            if (state == 0 and self.last_state[i] == 1
                    and time.ticks_diff(now, self.last_time[i]) > DEBOUNCE_TIME):
                self.last_time[i] = now
                label = "BUTTON %d PRESSED" % (i + 1)
                print()
                print(label)
                self.queue_message(label)
            self.last_state[i] = state

    def print_message_panel(self, heading, message):
        line_width = 48
        print()
        print("+--------------------------------------------------+")
        print("| " + heading)
        print("+--------------------------------------------------+")
        if not message:
            print("| (empty message)")
        else:
            line = ""
            line_bytes = 0
            for char in message:
                char_bytes = len(char.encode("utf-8"))
                if line and line_bytes + char_bytes > line_width:
                    print("| " + line)
                    line = ""
                    line_bytes = 0
                line += char
                line_bytes += char_bytes
            if line:
                print("| " + line)
        print("+--------------------------------------------------+")

    # ----------------------------------------------------------- console
    def poll_console(self, poller):
        """Non-blocking read of the USB serial console (stdin)."""
        while poller.poll(0):
            b = sys.stdin.buffer.read(1)
            if not b:
                return
            c = b[0]
            if c in (10, 13):
                if len(self.console) > 0:
                    print()
                    line = text(bytes(self.console))
                    self.console = bytearray()
                    self.process_serial_line(line)
            elif c in (8, 127):
                if len(self.console) > 0:
                    # remove one whole UTF-8 character
                    while len(self.console) > 0:
                        last = self.console.pop()
                        if last & 0xC0 != 0x80:
                            break
                    sys.stdout.write("\b \b")
            else:
                self.console.append(c)
                sys.stdout.buffer.write(b)

    def process_serial_line(self, line):
        address_text = line
        numeric = len(line) > 0
        if line.startswith("TO|"):
            address_text = line[3:]
            numeric = True
        else:
            numeric = is_digits(line.encode())

        if numeric:
            if not is_digits(address_text.encode()) or len(address_text) > 5:
                print("Invalid radio address. Enter a number from 1 to 65535.")
                return
            selected = int(address_text)
            if selected < 1 or selected > 65535:
                print("Invalid radio address. Enter a number from 1 to 65535.")
                return
            if selected == self.my_address:
                print("Cannot select this node's own address.")
                return
            self.destination = selected
            print("Recipient set to address", self.destination)
            return

        if line == "INFO":
            print("This node address:", self.my_address)
            print("Recipient address:",
                  self.destination if self.destination >= 1 else "not selected")
            return

        self.queue_message(line)

    # ----------------------------------------------------------- one pass
    def poll(self, poller=None):
        self.poll_buttons()
        if poller is not None:
            self.poll_console(poller)
        self.poll_radio()
        self.poll_timers()


# ---------------------------------------------------------------- main
def main():
    leds = []
    for pin in (RED_LED, GREEN_LED, YELLOW_LED):
        p = Pin(pin, Pin.OUT)
        p.value(0)
        leds.append(p)
    buttons = [Pin(n, Pin.IN, Pin.PULL_UP) for n in BUTTON_PINS]

    uart = UART(2, baudrate=115200, tx=LORA_TX, rx=LORA_RX,
                bits=8, parity=None, stop=1, rxbuf=1024)

    node = Node(uart, leds, buttons, radio_address_from_mac(unique_id()))
    time.sleep_ms(1000)
    node.configure_radio()
    node.banner()

    poller = select.poll()
    poller.register(sys.stdin, select.POLLIN)

    try:
        while True:
            node.poll(poller)
            time.sleep_ms(2)
    except KeyboardInterrupt:
        print("\nMessaging stopped. To restart, enter at the >>> prompt:")
        print('exec(open("main.py").read())')


if __name__ == "__main__":
    main()

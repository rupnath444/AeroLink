import io
import sys
from harness import *
# address folding vs C++ formula
mac=bytes([0x24,0x6f,0x28,0xaa,0xbb,0xcc]); mv=int.from_bytes(mac,'little')
f=((mv&0xFFFFFFFF)^((mv>>16)&0xFFFFFFFF)^((mv>>32)&0xFFFFFFFF)); assert M.radio_address_from_mac(mac)==f%65535+1
# parser
assert M.parse_rcv(b"+RCV=2,15,MSG|8|HI, a,b,c,-48,11")==(2,b"MSG|8|HI, a,b,c","-48","11")
assert M.parse_rcv("+RCV=2,8,MSG|1|é,-48,11".encode())[1]=="MSG|1|é".encode()
assert M.parse_rcv(b"+RCV=2,999,x,-1,1") is None and M.parse_rcv(b"+RCV=2,5,ab,-1,1") is None
print("parser ok")
# happy path with comma message
h=Hub(); A=mk(1,h); B=mk(2,h); log=[]
banner_output = out(A.banner)
assert all(line.strip() for line in banner_output.splitlines()), repr(banner_output)
print("banner spacing ok")
radio_status = out(lambda: (A.process_radio_line(b"+OK"),
                            A.process_radio_line(b"+ERR=1")))
assert radio_status == "RYLR: +ERR=1\n", radio_status
print("radio status ok")
o=out(lambda:(A.process_serial_line("2"),A.process_serial_line("Hello, world, 1,2"),run([A,B],500)))
assert ("INCOMING MESSAGE" in o and "Hello, world, 1,2" in o
        and "*************** MESSAGE DELIVERED ***************" in o
        and "DETAILS\nFrom: 1 | ID: 1" in o and "RSSI: -48" in o), o
assert not A.waiting_for_ack and A.queue==[]
print("happy ok")

panel = out(lambda:A.print_message_panel("TEST", "x"*49))
assert "| " + "x"*48 + "\n" in panel and "| x\n" in panel
empty_panel = out(lambda:A.print_message_panel("TEST", ""))
assert "| (empty message)\n" in empty_panel
print("message panel ok")
# queue of 4
o=out(lambda:([A.process_serial_line("m%d"%i) for i in range(4)],run([A,B],3000)))
assert o.count("MESSAGE DELIVERED")==4 and o.count("INCOMING MESSAGE")==4
print("queue ok")
# lost first transmission -> retry then deliver
h.count.clear(); h.drop=lambda f,p,n: f=="n1" and n==1
o=out(lambda:(A.process_serial_line("again"),run([A,B],6000)))
assert "Retry 1/3" in o and "DELIVERED" in o and o.count("INCOMING MESSAGE")==1
print("retry ok")
# lost ACK -> duplicate path, shown once
h.count.clear(); h.drop=lambda f,p,n: f=="n2" and p.startswith(b"ACK") and n==1
o=out(lambda:(A.process_serial_line("ackloss"),run([A,B],6000)))
assert o.count("INCOMING MESSAGE")==1 and "DUPLICATE" in o and "DELIVERED" in o
print("dup ok")
# total loss -> FAILED and queue continues
h.count.clear(); h.drop=lambda f,p,n: f=="n1" and b"doomed" in p
o=out(lambda:(A.process_serial_line("doomed"),A.process_serial_line("next"),run([A,B],20000)))
assert "DELIVERY FAILED" in o and o.count("MESSAGE DELIVERED")==1 and "next" in o
print("fail ok")
# validations
o=out(lambda:(A.process_serial_line("1"),A.process_serial_line("99999"),A.process_serial_line("TO|abc"),A.process_serial_line("INFO"),A.process_serial_line("x"*300)))
assert "own address" in o and "Invalid" in o and "too long" in o
# button
A.buttons[0].v=0; o=out(lambda:(A.poll(),)); A.buttons[0].v=1
print("button/validation ok")

class ConsoleOutput(io.StringIO):
    def __init__(self):
        super().__init__()
        self.buffer = self
    def write(self, value):
        if isinstance(value, bytes):
            value = value.decode()
        return super().write(value)

class ConsolePoller:
    def __init__(self, count):
        self.remaining = count
    def poll(self, timeout):
        if self.remaining:
            self.remaining -= 1
            return [(None, 1)]
        return []

stdin, stdout = sys.stdin, sys.stdout
try:
    sys.stdin = type("ConsoleInput", (), {"buffer": io.BytesIO(b"INFO\r")})()
    sys.stdout = ConsoleOutput()
    A.poll_console(ConsolePoller(5))
    console_output = sys.stdout.getvalue()
finally:
    sys.stdin, sys.stdout = stdin, stdout
assert console_output.startswith("INFO\n")
assert "This node address:" in console_output
print("console echo ok")

class MainUART:
    def __init__(self, *args, **kwargs):
        pass
    def write(self, data):
        return len(data)

class MainPoller:
    def register(self, *args):
        pass

original_uart = M.UART
had_poll = hasattr(M.select, "poll")
original_poll = getattr(M.select, "poll", None)
original_node_poll = M.Node.poll
def interrupt_poll(self, poller):
    raise KeyboardInterrupt
try:
    M.UART = MainUART
    M.select.poll = MainPoller
    M.Node.poll = interrupt_poll
    main_output = out(M.main)
finally:
    M.UART = original_uart
    if had_poll:
        M.select.poll = original_poll
    else:
        del M.select.poll
    M.Node.poll = original_node_poll
assert "Messaging stopped." in main_output
assert 'exec(open("main.py").read())' in main_output
assert "Traceback" not in main_output
print("clean interrupt ok")

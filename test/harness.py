import sys, types, time as _t, importlib.util
# fake clock + micropython time funcs
clock = [0]
_t.ticks_ms = lambda: clock[0]
_t.ticks_diff = lambda a, b: a - b
_t.sleep_ms = lambda ms: clock.__setitem__(0, clock[0] + ms)
m = types.ModuleType("machine")
class Pin:
    OUT=1; IN=0; PULL_UP=2
    def __init__(s,*a,**k): s.v=0
    def value(s,x=None):
        if x is None: return s.v
        s.v=x
m.Pin=Pin; m.UART=object; m.unique_id=lambda: bytes([0x24,0x6f,0x28,0xaa,0xbb,0xcc])
sys.modules["machine"]=m
sys.modules["select"]=types.ModuleType("select"); sys.modules["select"].POLLIN=1
import os
spec=importlib.util.spec_from_file_location("main", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "main.py"))
M=importlib.util.module_from_spec(spec); spec.loader.exec_module(M)

class FakeUart:
    def __init__(s,name,hub): s.name=name; s.hub=hub; s.inbox=bytearray(); s.sent=[]
    def write(s,b): s.hub.tx(s,bytes(b))
    def read(s):
        if not s.inbox: return None
        d=bytes(s.inbox); s.inbox.clear(); return d
class Hub:
    def __init__(s): s.nodes={}; s.drop=lambda frm,payload,n: False; s.count={}
    def tx(s,frm,b):
        line=b.strip()
        if not line.startswith(b"AT+SEND="): return
        body=line[8:]; a,l,rest=body.split(b",",2)
        payload=rest[:int(l)]
        frm.inbox+=b"+OK\r\n"
        key=(frm.name,payload); s.count[key]=s.count.get(key,0)+1
        if s.drop(frm.name,payload,s.count[key]): return
        dst=s.nodes[int(a)]
        dst.inbox+=b"+RCV=%d,%d,%s,-48,11\r\n"%(frm.addr,len(payload),payload)
def mk(addr,hub):
    u=FakeUart("n%d"%addr,hub); u.addr=addr; hub.nodes[addr]=u
    n=M.Node(u,[Pin(),Pin(),Pin()],[Pin(),Pin(),Pin(),Pin()],addr)
    return n
def run(nodes,ms):
    for _ in range(ms//2):
        for n in nodes: n.poll()
        clock[0]+=2
def out(fn):
    import io,contextlib
    b=io.StringIO()
    with contextlib.redirect_stdout(b): fn()
    return b.getvalue()

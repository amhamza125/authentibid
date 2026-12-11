"""Offline harness: stub genlayer runtime, load AuthentiBid.py, drive it.
Chain model: sent value lands in contract balance first and stays on revert
(stray accounted away in expect_err); emitted transfers leave immediately.
conserve(): physical balance == lockedw + credw after every successful call.
"""
import sys, os, types, json, hashlib, calendar, datetime as _dt

TRANSFERS = []
WEB = {}
PROMPT_FN = None
PROMPT_CALLS = {"n": 0}
CLOCK = {"iso": "2026-12-11T00:00:00"}

class UserError(Exception):
    pass

class _Msg:
    sender_address = "0x" + "a" * 40
    value = 0
    @property
    def datetime(self):
        return CLOCK["iso"]

class _Resp:
    def __init__(self, body, status=200, url=None):
        self.body = body
        self.status = status
        self.url = url

class _Web:
    @staticmethod
    def get(url):
        if url not in WEB:
            raise Exception("unreachable: " + str(url))
        v = WEB[url]
        if isinstance(v, tuple):
            return _Resp(v[0], 200, v[1])
        return _Resp(v, 200, url)

class _Nondet:
    web = _Web()
    @staticmethod
    def exec_prompt(prompt, response_format=None, images=None):
        assert PROMPT_FN is not None, "no jury stub set"
        PROMPT_CALLS["n"] += 1
        return PROMPT_FN(prompt, images)

class _Eq:
    @staticmethod
    def strict_eq(fn):
        return fn()

class _Public:
    def write(self, fn):
        return fn
    write.payable = staticmethod(lambda fn: fn)
    def view(self, fn):
        return fn

class _Recipient:
    def __init__(self, addr):
        self.addr = str(addr)
    def emit_transfer(self, value=None):
        TRANSFERS.append((self.addr, int(value)))

class _Contract:
    balance = 0

gl = types.ModuleType("genlayer")
gl.contract = types.SimpleNamespace(Contract=_Contract)
gl.public = _Public()
gl.vm = types.SimpleNamespace(UserError=UserError)
gl.message = _Msg()
gl.nondet = _Nondet()
gl.eq_principle = _Eq()
gl.evm = types.SimpleNamespace(contract_interface=lambda cls: _Recipient)
storage = types.ModuleType("genlayer.storage")

class GenerationError(Exception):
    pass

_ALLOCATING = {"on": False}

class TreeMap(dict):
    def __init__(self, *args, **kwargs):
        if not _ALLOCATING["on"]:
            raise GenerationError(
                "generic storage classes can not be instantiated with "
                "__init__, please, use gl.storage.inmem_allocate")
        super().__init__(*args, **kwargs)

def _inmem_allocate(cls, *args, **kwargs):
    _ALLOCATING["on"] = True
    try:
        return cls(*args, **kwargs)
    finally:
        _ALLOCATING["on"] = False

storage.TreeMap = TreeMap
storage.GenerationError = GenerationError
storage.inmem_allocate = _inmem_allocate
gtypes = types.ModuleType("genlayer.types")
gtypes.Address = lambda a: str(a)
gtypes.u256 = int
gtypes.bigint = int
sys.modules["genlayer"] = gl
sys.modules["genlayer.storage"] = storage
sys.modules["genlayer.types"] = gtypes

_HERE = os.path.dirname(os.path.abspath(__file__))
SRC_PATH = next(p for p in (os.path.join(_HERE, "..", "AuthentiBid.py"),
                            os.path.join(_HERE, "..", "contract", "AuthentiBid.py"))
                if os.path.exists(p))
SRC = open(SRC_PATH).read()
assert "TreeMap()" not in SRC
ns = {}
exec(compile(SRC, SRC_PATH, "exec"), ns)
AuthentiBid = ns["AuthentiBid"]
extract = ns["_extract_text"]

A = "0xd2af69bb67d446526661a80a280820599c601ed3"   # seller
B = "0x0bba411375d7074178980e610b5311dd6ed34d74"   # bidder 1
C = "0x6fa23bd191266a8680c195ec6a618d2d9d584cab"   # bidder 2
D = "0x" + "4" * 40                                # bidder 3 / outsider
POOL = "0x000000000000000000000000000000000000dead"
T0 = calendar.timegm((2026, 12, 11, 0, 0, 0))

_MAPS = ("listings", "bids", "bids_of", "dup_index", "commit_index", "balances")
_SCALARS = ("min_win", "max_win", "assess_win", "bond_bps", "dep_bps",
            "fake_win_bps", "max_bids", "next_id", "lockedw", "credw",
            "n_listings", "n_bids", "n_settled", "n_unsold", "n_fake",
            "n_inconclusive", "n_defaulted", "n_expired", "n_cancelled")

def set_time(unix):
    CLOCK["iso"] = _dt.datetime.utcfromtimestamp(unix).strftime("%Y-%m-%dT%H:%M:%S")

def fresh(min_win=60, max_win=3600, assess=600, bond_bps=2000, dep_bps=1000, fake_bps=5000, max_bids=25):
    TRANSFERS.clear()
    WEB.clear()
    PROMPT_CALLS["n"] = 0
    globals()["PROMPT_FN"] = None
    set_time(T0)
    gl.message.sender_address = A
    c = AuthentiBid.__new__(AuthentiBid)
    _ALLOCATING["on"] = True
    try:
        for m in _MAPS:
            setattr(c, m, TreeMap())
    finally:
        _ALLOCATING["on"] = False
    AuthentiBid.__init__(c, min_win, max_win, assess, bond_bps, dep_bps, fake_bps, max_bids)
    c.balance = 0
    return c

def call(c, sender, fn, *args, value=0):
    gl.message.sender_address = sender
    gl.message.value = value
    if value:
        c.balance += value
    before = len(TRANSFERS)
    try:
        out = fn(*args)
    finally:
        for (_r, amt) in TRANSFERS[before:]:
            c.balance -= amt
    conserve(c)
    return out

def conserve(c):
    accounted = int(c.lockedw) + int(c.credw)
    assert int(c.balance) == accounted, \
        f"conservation broken: balance={c.balance} locked={c.lockedw} cred={c.credw}"

def _snap(c):
    parts = [json.dumps(dict(getattr(c, m)), sort_keys=True) for m in _MAPS]
    parts += [str(getattr(c, s)) for s in _SCALARS]
    parts.append(str(len(TRANSFERS)))
    return tuple(parts)

def expect_err(c, sender, fn, *args, code, value=0):
    snap = _snap(c)
    bal = int(c.balance)
    try:
        call(c, sender, fn, *args, value=value)
    except UserError as e:
        assert str(e) == code, f"expected {code}, got {e}"
        assert _snap(c) == snap, f"state changed on {code}"
        if value:
            assert int(c.balance) == bal + value
            c.balance = bal
        else:
            assert int(c.balance) == bal, f"balance moved on {code}"
        return
    raise AssertionError(f"expected UserError {code}, call succeeded")

def page(text):
    return ("<html><head><title>t</title><style>x{}</style></head><body><p>"
            + text + "</p><script>evil()</script></body></html>").encode()

def bound_hash(body):
    return hashlib.sha256(extract(body).encode()).hexdigest()

def commitment(amount, salt, bidder):
    return hashlib.sha256(f"{amount}:{salt}:{bidder}".encode()).hexdigest()

def jury(verdict, reason, flag="NONE"):
    def fn(prompt, images=None):
        return {"verdict": verdict, "reason_code": reason, "injection_flag": flag}
    return fn

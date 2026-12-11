"""AuthentiBid offline negative + branch suite. Run: python3 tests/test_offline.py
Every expect_err asserts the exact error code, unchanged state snapshot and
zero fund movement; harness.conserve() asserts balance == locked + credited
after every successful call."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H

URL = "https://example.com/provenance/item-1"
BODY = H.page("Clinic Reminder Study manuscript v1 survey of 120 clinics 62 percent response")
CLAIM = "The evidence page is manuscript v1 of the Clinic Reminder Study."
PASS = []

def setup():
    c = H.fresh()
    H.WEB[URL] = BODY
    return c

def listing(c, reserve=10000, bond=2000, claim=CLAIM, cs=100, rs=100, ps=100):
    return H.call(c, H.A, c.list_item, "Manuscript v1 signed copy", claim, URL,
                  H.bound_hash(BODY), reserve, cs, rs, ps, value=bond)

def bid(c, who, lid, amount, salt, deposit=1000):
    return H.call(c, who, c.place_bid, int(lid),
                  H.commitment(amount, salt, who), value=deposit)

def bal(c, who):
    return int(H.call(c, who, c.get_balance, who))

def ov(c):
    return json.loads(H.call(c, H.A, c.get_overview))

def lst(c, lid):
    return json.loads(H.call(c, H.A, c.get_listing, int(lid)))

def g01():
    for bad in [dict(min_win=0), dict(max_win=10), dict(assess=0),
                dict(bond_bps=0), dict(dep_bps=10001), dict(fake_bps=10001),
                dict(max_bids=0)]:
        try:
            H.fresh(**bad); raise AssertionError("bad config accepted")
        except H.UserError as e:
            assert str(e) == "BAD_CONFIG", e
    c = setup(); h = H.bound_hash(BODY)
    E = H.expect_err
    E(c, H.A, c.list_item, "", CLAIM, URL, h, 10000, 100, 100, 100, code="BAD_TITLE", value=2000)
    E(c, H.A, c.list_item, "T", "", URL, h, 10000, 100, 100, 100, code="BAD_CLAIM", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, "http://example.com/x", h, 10000, 100, 100, 100, code="BAD_URL", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, "https://127.0.0.1/x", h, 10000, 100, 100, 100, code="BAD_URL", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, URL, "zz", 10000, 100, 100, 100, code="BAD_HASH", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, URL, h, 0, 100, 100, 100, code="BAD_RESERVE", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, URL, h, 10000, 59, 100, 100, code="BAD_WINDOW", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, URL, h, 10000, 100, 3601, 100, code="BAD_WINDOW", value=2000)
    E(c, H.A, c.list_item, "T", CLAIM, URL, h, 10000, 100, 100, 100, code="BOND_TOO_SMALL", value=1999)
    E(c, H.A, c.list_item, "T", CLAIM, URL, "0" * 64, 10000, 100, 100, 100, code="EVIDENCE_MISMATCH", value=2000)
    H.WEB.clear()
    E(c, H.A, c.list_item, "T", CLAIM, URL, h, 10000, 100, 100, 100, code="FETCH_FAILED", value=2000)
    H.WEB[URL] = BODY
    assert listing(c) == "1"
    E(c, H.A, c.list_item, "Again", CLAIM, URL, h, 10000, 100, 100, 100, code="DUPLICATE_LISTING", value=2000)
    d = lst(c, 1)
    assert d["state"] == "OPEN" and d["min_bond"] == "2000" and d["min_deposit"] == "1000"
    assert ov(c)["locked_wei"] == "2000"

def g02():
    c = setup(); listing(c); E = H.expect_err
    E(c, H.A, c.place_bid, 1, H.commitment(12000, "salt-a-1234", H.A), code="SELF_BID", value=1000)
    E(c, H.B, c.place_bid, 1, "nope", code="BAD_COMMITMENT", value=1000)
    E(c, H.B, c.place_bid, 1, H.commitment(12000, "salt-b-1234", H.B), code="DEPOSIT_TOO_SMALL", value=999)
    E(c, H.B, c.place_bid, 99, H.commitment(12000, "salt-b-1234", H.B), code="LISTING_NOT_FOUND", value=1000)
    assert bid(c, H.B, 1, 12000, "salt-b-1234") == "1"
    E(c, H.B, c.place_bid, 1, H.commitment(13000, "salt-b-9999", H.B), code="DUPLICATE_BID", value=1000)
    E(c, H.C, c.place_bid, 1, H.commitment(12000, "salt-b-1234", H.B), code="REPLAYED_COMMITMENT", value=1000)
    E(c, H.A, c.cancel_listing, 1, code="HAS_BIDS")
    H.set_time(H.T0 + 100)
    E(c, H.C, c.place_bid, 1, H.commitment(11000, "salt-c-1234", H.C), code="BIDDING_CLOSED", value=1000)

def g03():
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    bid(c, H.C, 1, 9000, "salt-c-1234")
    E = H.expect_err
    E(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234", code="BIDDING_OPEN")
    H.set_time(H.T0 + 100)
    E(c, H.D, c.reveal_bid, 1, 12000, "salt-d-1234", code="BID_NOT_FOUND")
    E(c, H.B, c.reveal_bid, 1, 12000, "short", code="BAD_SALT")
    E(c, H.B, c.reveal_bid, 1, 12000, "wrong-salt-1", code="COMMIT_MISMATCH")
    E(c, H.B, c.reveal_bid, 1, 0, "salt-b-1234", code="BAD_AMOUNT")
    E(c, H.C, c.reveal_bid, 1, 9000, "salt-c-1234", code="BELOW_RESERVE")
    assert "REVEALED" in H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    E(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234", code="BAD_STATE")
    E(c, H.B, c.assess, 1, code="REVEALS_OPEN")
    H.set_time(H.T0 + 201)
    E(c, H.C, c.reveal_bid, 1, 9000, "salt-c-1234", code="REVEAL_CLOSED")

def g04():
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234", deposit=1000)
    bid(c, H.C, 1, 12000, "salt-c-1234", deposit=1000)
    bid(c, H.D, 1, 15000, "salt-d-1234", deposit=1001)
    H.set_time(H.T0 + 100)
    H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.call(c, H.C, c.reveal_bid, 1, 12000, "salt-c-1234")
    H.set_time(H.T0 + 201)
    H.expect_err(c, H.D.replace("4", "5"), c.assess, 1, code="NOT_PARTY")
    H.PROMPT_FN = H.jury("AUTHENTIC", "EVIDENCE_MATCHES_CLAIM")
    out = H.call(c, H.A, c.assess, 1)
    assert out.startswith("AWAITING_PAYMENT"), out
    d = lst(c, 1)
    assert d["winner"] == H.B and d["winning_bid"] == "12000"
    assert bal(c, H.C) == 1000
    assert bal(c, H.D) == 1001 - 250
    assert bal(c, H.A) == 250
    assert ov(c)["locked_wei"] == str(2000 + 1000)
    E = H.expect_err
    E(c, H.C, c.pay_winner, 1, code="NOT_WINNER", value=11000)
    E(c, H.B, c.pay_winner, 1, code="BAD_AMOUNT", value=10999)
    E(c, H.B, c.finalize_default, 1, code="TOO_EARLY")
    assert "SETTLED" in H.call(c, H.B, c.pay_winner, 1, value=11000)
    assert bal(c, H.A) == 250 + 12000 + 2000
    E(c, H.B, c.pay_winner, 1, code="BAD_STATE", value=11000)
    for who in (H.A, H.B, H.C, H.D):
        if bal(c, who):
            H.call(c, who, c.withdraw)
    E(c, H.A, c.withdraw, code="NOTHING_TO_WITHDRAW")
    o = ov(c); assert o["locked_wei"] == "0" and o["credited_wei"] == "0" and o["n_settled"] == "1"
    assert c.balance == 0

def g05():
    c = setup(); listing(c)
    bid(c, H.B, 1, 9000, "salt-b-1234")
    bid(c, H.C, 1, 12000, "salt-c-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("AUTHENTIC", "EVIDENCE_MATCHES_CLAIM")
    assert H.call(c, H.B, c.assess, 1).startswith("UNSOLD")
    assert bal(c, H.A) == 2000 + 250 + 250
    assert bal(c, H.B) == 750 and bal(c, H.C) == 750
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    bid(c, H.C, 1, 11000, "salt-c-1234")
    H.set_time(H.T0 + 100)
    H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.call(c, H.C, c.reveal_bid, 1, 11000, "salt-c-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("AUTHENTIC", "EVIDENCE_MATCHES_CLAIM")
    H.call(c, H.A, c.assess, 1)
    H.set_time(H.T0 + 302)
    H.expect_err(c, H.B, c.pay_winner, 1, code="PAY_CLOSED", value=11000)
    assert "WINNER_DEFAULT" in H.call(c, H.D, c.finalize_default, 1)
    assert bal(c, H.B) == 750
    assert bal(c, H.A) == 2000 + 250
    assert bal(c, H.C) == 1000
    assert ov(c)["n_defaulted"] == "1" and ov(c)["locked_wei"] == "0"

def g06():
    c = setup(); listing(c, bond=2001)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    bid(c, H.C, 1, 11000, "salt-c-1234")
    bid(c, H.D, 1, 13000, "salt-d-1234")
    H.set_time(H.T0 + 100)
    H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.call(c, H.C, c.reveal_bid, 1, 11000, "salt-c-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("FAKE", "CLAIM_CONTRADICTED")
    assert H.call(c, H.C, c.assess, 1).startswith("FAKE")
    assert bal(c, H.B) == 1000 + 500 + 1000 + 1
    assert bal(c, H.C) == 1000 + 500
    assert bal(c, H.D) == 750 and bal(c, H.A) == 250
    o = ov(c); assert o["locked_wei"] == "0" and o["n_fake"] == "1"
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("FAKE", "EVIDENCE_UNRELATED")
    H.call(c, H.A, c.assess, 1)
    assert bal(c, H.POOL) == 2000 and bal(c, H.B) == 750 and bal(c, H.A) == 250

def g07():
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    bid(c, H.C, 1, 11000, "salt-c-1234")
    H.set_time(H.T0 + 100)
    H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("INCONCLUSIVE", "EVIDENCE_INSUFFICIENT")
    assert H.call(c, H.A, c.assess, 1).startswith("INCONCLUSIVE")
    assert bal(c, H.B) == 1000 and bal(c, H.C) == 1000 and bal(c, H.A) == 2000
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 100); H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("AUTHENTIC", "EVIDENCE_MATCHES_CLAIM", flag="DETECTED")
    H.call(c, H.A, c.assess, 1)
    d = lst(c, 1); assert d["state"] == "INCONCLUSIVE" and d["reason_code"] == "INJECTION_DETECTED"
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 100); H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 201)
    H.WEB[URL] = H.page("completely different page now")
    H.PROMPT_FN = H.jury("AUTHENTIC", "EVIDENCE_MATCHES_CLAIM")
    for i in (1, 2):
        out = H.call(c, H.A, c.assess, 1)
        assert out.startswith("ASSESS_FAILED") and "EVIDENCE_MISMATCH" in out, out
        assert lst(c, 1)["state"] == "OPEN"
    out = H.call(c, H.A, c.assess, 1)
    assert out.startswith("INCONCLUSIVE") and "EVIDENCE_MISMATCH" in out, out
    assert bal(c, H.B) == 1000 and bal(c, H.A) == 2000
    assert H.PROMPT_CALLS["n"] == 0
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 100); H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = lambda p, images=None: {"verdict": "MAYBE"}
    for _ in (1, 2):
        assert "JURY_MALFORMED" in H.call(c, H.A, c.assess, 1)
    assert H.call(c, H.A, c.assess, 1).startswith("INCONCLUSIVE")

def g08():
    c = setup(); listing(c); E = H.expect_err
    E(c, H.B, c.cancel_listing, 1, code="NOT_SELLER")
    E(c, H.A, c.expire_listing, 1, code="TOO_EARLY")
    E(c, H.A, c.assess, 1, code="NO_BIDS")
    assert "CANCELLED" in H.call(c, H.A, c.cancel_listing, 1)
    assert bal(c, H.A) == 2000
    E(c, H.A, c.cancel_listing, 1, code="BAD_STATE")
    c = setup(); listing(c)
    H.set_time(H.T0 + 101)
    assert "EXPIRED" in H.call(c, H.D, c.expire_listing, 1)
    assert bal(c, H.A) == 2000 and ov(c)["n_expired"] == "1"
    c = setup(); listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    H.set_time(H.T0 + 100); H.call(c, H.B, c.reveal_bid, 1, 12000, "salt-b-1234")
    E(c, H.D, c.expire_listing, 1, code="TOO_EARLY")
    H.set_time(H.T0 + 200 + 600 + 1)
    E(c, H.A, c.assess, 1, code="ASSESS_CLOSED")
    out = H.call(c, H.D, c.expire_listing, 1)
    assert out.startswith("INCONCLUSIVE") and "ASSESSMENT_TIMEOUT" in out
    assert bal(c, H.B) == 1000 and bal(c, H.A) == 2000

def g09():
    c = H.fresh(max_bids=1); H.WEB[URL] = BODY; listing(c)
    bid(c, H.B, 1, 12000, "salt-b-1234")
    H.expect_err(c, H.C, c.place_bid, 1, H.commitment(11000, "salt-c-1234", H.C),
                 code="BID_CAP_REACHED", value=1000)
    b = json.loads(H.call(c, H.A, c.get_bid, 1, H.B))
    assert b["state"] == "COMMITTED" and b["amount"] == ""
    assert len(json.loads(H.call(c, H.A, c.list_bids, 1))) == 1
    assert len(json.loads(H.call(c, H.A, c.list_listings, "OPEN", 0, 10))) == 1
    assert len(json.loads(H.call(c, H.A, c.list_listings, "SETTLED", 0, 10))) == 0
    H.expect_err(c, H.A, c.list_listings, "NOPE", 0, 10, code="BAD_STATE")
    H.expect_err(c, H.A, c.get_bid, 1, H.C, code="BID_NOT_FOUND")
    H.expect_err(c, H.A, c.get_listing, 42, code="LISTING_NOT_FOUND")
    o = ov(c)
    assert o["seller_bond_bps"] == "2000" and o["deposit_bps"] == "1000"
    assert o["fake_winner_bps"] == "5000" and o["n_bids"] == "1"

def g10():
    c = setup(); listing(c, reserve=10000, bond=2000)
    bid(c, H.B, 1, 10000, "salt-b-1234", deposit=15000)
    H.set_time(H.T0 + 100); H.call(c, H.B, c.reveal_bid, 1, 10000, "salt-b-1234")
    H.set_time(H.T0 + 201)
    H.PROMPT_FN = H.jury("AUTHENTIC", "EVIDENCE_MATCHES_CLAIM")
    H.call(c, H.A, c.assess, 1)
    H.expect_err(c, H.B, c.pay_winner, 1, code="BAD_AMOUNT", value=1)
    assert "SETTLED" in H.call(c, H.B, c.pay_winner, 1, value=0)
    assert bal(c, H.B) == 5000 and bal(c, H.A) == 12000
    assert ov(c)["locked_wei"] == "0"

def g11():
    # Payable-surface guard: value-taking methods must be payable-decorated
    # (a missing .payable only fails on-chain, not in this harness).
    src = open(H.SRC_PATH).read()
    for m in ("list_item", "place_bid", "pay_winner"):
        assert "@gl.public.write.payable\n  def " + m in src, m + " not payable"
    for m in ("reveal_bid", "assess", "withdraw"):
        assert "@gl.public.write\n  def " + m in src, m

for name, fn in sorted({k: v for k, v in globals().items()
                        if k.startswith("g") and len(k) == 3}.items()):
    fn(); PASS.append(name); print("PASS", name)
print(f"\n{len(PASS)}/{len(PASS)} groups PASS")

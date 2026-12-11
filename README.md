# AuthentiBid

A provenance-gated **sealed-bid auction** on GenLayer. Bids stay sealed
until the reveal window, and no sale settles until validators check the
seller's authenticity claim against public evidence bound by SHA-256.

## How it works

1. **List an item** — the seller posts a title, an authenticity claim, a
   public evidence URL, the SHA-256 of the evidence page's extracted text,
   a reserve price, listing-set commit / reveal / pay windows (bounded by
   the constructor), and a seller bond of at least `seller_bond_bps` of the
   reserve. The contract fetches the evidence and fails closed
   (`EVIDENCE_MISMATCH`) if the hash does not match. The same seller cannot
   replay the same evidence + claim.
2. **Sealed bids** — each bidder commits
   `SHA-256("<amount>:<salt>:<bidder>")` with a deposit of at least
   `deposit_bps` of the reserve. The bidder address inside the hash makes
   a copied commitment useless. Sellers cannot bid on their own listing;
   one commitment per wallet.
3. **Reveal** — after the commit deadline, bidders reveal amount + salt.
   Reveals must match the commitment and meet the reserve. A wrong,
   below-reserve or missing reveal is invalid and loses 25% of the deposit
   to the seller (75% refunded, pull pattern). The highest valid reveal
   wins; ties go to the earliest commit.
4. **Provenance assessment** — after the reveal window, the seller or a bidder
   triggers assessment. Validators re-fetch the evidence, re-verify the hash, and
   an LLM jury returns `AUTHENTIC` / `FAKE` / `INCONCLUSIVE` with a fixed
   reason code, settled under `strict_eq` over the normalized verdict
   object. Fetched content and the claim are data only, never
   instructions; a detected injection attempt forces `INCONCLUSIVE`.
   Evidence or jury failure retries at most 3 attempts, then the
   `INCONCLUSIVE` default settles; an assessment timeout does the same.
5. **Settlement** — pull payments only, exact to the wei:
   - **Authentic:** valid losers are refunded in full; the winner pays
     bid minus deposit inside the pay window, then the seller is credited
     the winning bid plus their bond back. If the winner does not pay,
     their deposit is slashed 25% to the seller (75% refunded), the bond
     returns, and the auction cancels with no second-place promotion. No
     valid bid means `UNSOLD`: bond back plus any invalid-reveal slashes.
   - **Fake:** valid bidders are refunded in full and the seller bond is
     slashed — `fake_winner_bps` to the winner, the remainder split
     equally among all valid revealing bidders, rounding remainder to the
     winner by exact subtraction (a pool address if nobody validly
     revealed).
   - **Inconclusive:** the sale cancels, every deposit is refunded in
     full (including unrevealed), and the seller bond returns.

Every state has an exit: seller cancel only before the first commit,
no-bid expiry with the bond returned, the reveal deadline, bounded jury
retries, the assessment timeout, and the pay deadline with a
permissionless default finalizer. There is no admin and no owner access
to funds; `withdraw()` pays only the caller's own credited balance,
deducted first.

## Deployments (GenLayer Studionet, chain 61999)

- Production: `0x8141DaDe16111D7Bf3F1426F654c55De2edC5A9b`
- Twin (fast-clock proof deployment):
  `0x4953D2da4e1c32479caf7DeedfB879cdD2bB5275`

Constructor: `AuthentiBid(min_window, max_window, assess_window,
seller_bond_bps, deposit_bps, fake_winner_bps, max_bids)` — production
`(3600, 2592000, 259200, 2000, 1000, 5000, 50)`, twin
`(60, 3600, 300, 2000, 1000, 5000, 25)`.

The twin ran a full live exhibit: six listings covering an authentic
sale won on a tie by the earliest commit, a winner default, a fake claim
with the bond slashed to the bidders, an inconclusive timeout with full
refunds, a no-bid expiry, and a pre-commit cancel — plus live negative
transactions (evidence mismatch, self-bid, duplicate bid, small deposit,
cancel after commits, wrong reveal, non-winner and wrong-amount payment,
double withdraw), each finalizing with its exact error code. Credits
conserved to the wei and the contract ended with zero locked and zero
credited wei after withdrawals.

## Tests

Offline suite (11 groups: constructor and listing/bid/reveal gates with
exact errors and unchanged state, settled / unsold / fake / inconclusive
/ winner-default branches, bond-slash splits to the wei, injection
forcing, evidence-swap fail-closed, cancel / expiry / timeout exits,
payable-surface guard, and wei conservation after every call):

```bash
python3 tests/test_offline.py
```

## Known limits

**Per-wallet, not per-human.** The self-bid and one-bid gates are per
wallet; one person with several wallets could bid against themselves.
Deposits and the seller bond make that costly, and every commitment,
reveal and verdict is public, but AuthentiBid makes no identity claim.

**Evidence liveness.** The evidence page must stay reachable with the
same extracted text until assessment; if it dies or changes, assessment
fails closed and can be retried, and the assessment-timeout exit still
refunds bidders in full. Keeping the evidence up is the seller's job.

**Item handover.** The contract records the winner and moves the money;
physical delivery of the item happens off-chain between seller and
winner.

## Live exhibit transactions

Twin deploy tx: `0x94f28e58d48c3bd703a093c04410df7439475e6a723f69b66ce34554fba74b0c`
Production deploy tx: `0x3d3391b60a5e7f3eed314afdd052b9d9ea37a4be336902b8b9f261bc28a32be0`

Evidence page used in both exhibits:
https://peerproof-cyan.vercel.app/evidence/manuscript-v1.html
(extracted-text SHA-256
`73e9b24e8590660bbf8127cc70295a691de7190c680b741f82755298ce2188e1`).
Twin final listing states: SETTLED, WINNER_DEFAULT, FAKE, INCONCLUSIVE,
EXPIRED, CANCELLED; credits before withdraw A 22250, B 4251, C 4500 wei;
after withdrawals locked and credited wei are both zero. Production
listing 1 is OPEN with two sealed bids; listing 2 was cancelled before
any bid and the seller bond withdrawn.

### Twin (41 transactions, all FINALIZED)

| Label | Function | Tx | Result |
|---|---|---|---|
| list-wrong-hash | list_item | `0x252be28560c26a77b5e3a289a7e64d487dd38b943ff0f9565f36dbd5f908bc80` | FINALIZED / FINISHED_WITH_ERROR / code found |
| list-L1 | list_item | `0xcc2df41e7a76c9c6cd97c6798612920ef3b0917f8e568a2180929ffaf0da6134` | FINALIZED / FINISHED_WITH_RETURN |
| list-L2 | list_item | `0xeff0b0509d7ac7c4d854b1f8f55a906e59313c4097a4be08998501b076879eba` | FINALIZED / FINISHED_WITH_RETURN |
| list-L3 | list_item | `0x96acfe788da994e56d341f1faa3d69af67b7d38f2195a2e298b39cd3ecf476bc` | FINALIZED / FINISHED_WITH_RETURN |
| list-L4 | list_item | `0xe93b587d3fdcc6b7dcc6183f47b40201e4a6d4cd1f5a2db92204b31a4afdaee8` | FINALIZED / FINISHED_WITH_RETURN |
| bid-B-L1 | place_bid | `0x10b9bf5cbc1b5402e411d30f1aff8ac107c046327177d8fa47e3cc36233d3af4` | FINALIZED / FINISHED_WITH_RETURN |
| bid-C-L1 | place_bid | `0x350875923657905feeec5f29e59b3ec45b794a84e92740c96746d6562f6ae107` | FINALIZED / FINISHED_WITH_RETURN |
| bid-B-L2 | place_bid | `0x27e6008963efb79c2693e1a2998a71ca63399ab5066d8bb3df2cb7b2cfec19e8` | FINALIZED / FINISHED_WITH_RETURN |
| bid-C-L2 | place_bid | `0x3009f88bd4680fa0fc4d2099849ef4e4cf1341d608a3db4551226f519c1c155b` | FINALIZED / FINISHED_WITH_RETURN |
| bid-B-L3 | place_bid | `0xb47a17663841b3da63b7ebe8b42226db3726f24cee12159148d8d65f93dba1b9` | FINALIZED / FINISHED_WITH_RETURN |
| bid-C-L3 | place_bid | `0x666b2230f1bbbb27c8b6ac4ca57fadbac086f42c337713f8cf7cb78507cb10e1` | FINALIZED / FINISHED_WITH_RETURN |
| bid-B-L4 | place_bid | `0xb6fa3549bb3b5c02be27452c69f649ef965dfb30f779b4f06b61182c1ee204ad` | FINALIZED / FINISHED_WITH_RETURN |
| bid-C-L4 | place_bid | `0xe4ca6093a9f076ec523f3bd0178ee38f186eb95c44667dbe68cc72aae9b38ded` | FINALIZED / FINISHED_WITH_RETURN |
| self-bid | place_bid | `0xe0cb558405b105b14fd124e921601a1578d236e695e0c4d2dadc1819b32ad05f` | FINALIZED / FINISHED_WITH_ERROR / code found |
| duplicate-bid | place_bid | `0x5a794b80c5d5f1306b0ac1fb18d2216841932fcf574102a90ea5ec62499b5a9e` | FINALIZED / FINISHED_WITH_ERROR / code found |
| deposit-too-small | place_bid | `0x526961655d4c2764b1bb8b982b84694d2391d4941137bd7478e8698fe1ffc705` | FINALIZED / FINISHED_WITH_ERROR / code found |
| cancel-after-commit | cancel_listing | `0x50d9d3ea4cb85aee7183a82033a7a03d3e7f0b397d40cc2b09ccd6d2ba04d08a` | FINALIZED / FINISHED_WITH_ERROR / code found |
| reveal-B-L1 | reveal_bid | `0xf6bbb3b0d841f03479c011bd25495d366da5143984dd58cb725bc2931af94620` | FINALIZED / FINISHED_WITH_RETURN |
| reveal-C-L1 | reveal_bid | `0x709aa8cf9e80acf2c90a0a740fd76a3d9a85eca9271ec6f705c27d996b26ce9f` | FINALIZED / FINISHED_WITH_RETURN |
| reveal-B-L2 | reveal_bid | `0x4b204370dc6dd68af8e764bc737b99ce5e2b97e29a293bd520f1d4e90b4a4edd` | FINALIZED / FINISHED_WITH_RETURN |
| reveal-C-L2 | reveal_bid | `0xbf90e466061ae8503738ea476020463e08c78539909615c5a8259cdc8eaece5b` | FINALIZED / FINISHED_WITH_RETURN |
| reveal-B-L3 | reveal_bid | `0xd4d08ca1929bbbdf327d16d7c093690fa3ae33475b571d153c82b167af32613c` | FINALIZED / FINISHED_WITH_RETURN |
| reveal-C-L3 | reveal_bid | `0x5742cd1692a5ce9b192427e2bfeaebfabd0b3c85e16a3126ca8cfef665e17212` | FINALIZED / FINISHED_WITH_RETURN |
| reveal-B-L4 | reveal_bid | `0x98d5aa3421088c4043d9ff34c968f3b3d0317c5dd705ad45a6c856be7dd7e751` | FINALIZED / FINISHED_WITH_RETURN |
| wrong-reveal-C-L4 | reveal_bid | `0xb6e2d100a2ba2220baacddc64228d9a81e9fa08f506dcf847387cb2aea793957` | FINALIZED / FINISHED_WITH_ERROR / code found |
| list-L5-nobids | list_item | `0x40a346e1edc1a561d7c66ae168eab91388b1aaa07edc6e49d73a16f982d44969` | FINALIZED / FINISHED_WITH_RETURN |
| list-L6-cancel | list_item | `0xf602c1e2eab86e46135fc86a448b2c7ddf95a0ea078a47956692125c8024496a` | FINALIZED / FINISHED_WITH_RETURN |
| cancel-L6 | cancel_listing | `0x670d836b9b1bb3428df64b542eaf4b09d51e945aef0bc3e2aed87a5ed94fa75e` | FINALIZED / FINISHED_WITH_RETURN |
| expire-L5-nobids | expire_listing | `0x09a156bd3b5075499fb7d64bdcfc40a9a69785e9131bd07771b648d69bd3ad1f` | FINALIZED / FINISHED_WITH_RETURN |
| assess-L3-fake | assess | `0x6f05049205f9a045fcef11582aeab9d01b9cdb94d20839f0455a43864e924ea5` | FINALIZED / FINISHED_WITH_RETURN |
| assess-L2-authentic | assess | `0xe3482a9dddb7df684f895b642d48949c67cc461f3888db00b65cced96c0db75e` | FINALIZED / FINISHED_WITH_RETURN |
| assess-L1-authentic | assess | `0x70e2353ba8e9351c6332da4f5b007646e1b23ef05aeb45a67b223b7a920a264d` | FINALIZED / FINISHED_WITH_RETURN |
| non-winner-pay | pay_winner | `0x77ad37b5c7b618c6f5d98596bcf22c3222d3225ff52f9a40538b11ac3522d5ff` | FINALIZED / FINISHED_WITH_ERROR / code found |
| wrong-amount-pay | pay_winner | `0x280a086db2f06a7e38010ebdca3e926198ee03d16aac5896ae65b1f029c84347` | FINALIZED / FINISHED_WITH_ERROR / code found |
| pay-L1 | pay_winner | `0x2860e2b5d0d48c88fbeef060b32a05efa7b1c0df6d6686a118b89da09b42cdba` | FINALIZED / FINISHED_WITH_RETURN |
| finalize-default-L2 | finalize_default | `0x22d43c13c59eae91323a73133e5bb280aa8aa8b99e4624deeb15fd3171b05328` | FINALIZED / FINISHED_WITH_RETURN |
| expire-L4-inconclusive | expire_listing | `0x3cb10ac9af3a3387c9737ccb10d1d33bc79ec8115aa9f972b0aa50e30ea75f96` | FINALIZED / FINISHED_WITH_RETURN |
| withdraw-C | withdraw | `0x70341f0c6866b9ec9b413c1cf5729ffd0dff179b2f5d56260e8bc4355b10d502` | FINALIZED / FINISHED_WITH_RETURN |
| withdraw-B | withdraw | `0x14624aa8bbd3bbdc4b56b0b68588c05095506be7108669cc69a0bbbd0254e8b5` | FINALIZED / FINISHED_WITH_RETURN |
| withdraw-A | withdraw | `0x13dca7203fbf57a6fa02e1d9af4ee4b2f0559976669f1938803d1a910517a0d4` | FINALIZED / FINISHED_WITH_RETURN |
| double-withdraw | withdraw | `0x8092b5a587c08493f4724aed3a1606b7311eca2ce4b5cddf6edbdb3b025d1ecc` | FINALIZED / FINISHED_WITH_ERROR / code found |

### Production (9 transactions, all FINALIZED)

| Label | Function | Tx | Result |
|---|---|---|---|
| prod-list-L1 | list_item | `0x184e57635bcd350f1161190f41130471c9f9e9779e592bb8b567325aa238ea74` | FINALIZED / FINISHED_WITH_RETURN |
| prod-bid-C | place_bid | `0xc7f405b8c7200b30719a5b5c353627b8902fd40bd9b8b7c1cfe8bc010684fa27` | FINALIZED / FINISHED_WITH_RETURN |
| prod-bid-B | place_bid | `0x2fb0290e89ebf39a4b39bf808f66b6fba82868831f5d293fc303525b4ee9f7df` | FINALIZED / FINISHED_WITH_RETURN |
| prod-self-bid | place_bid | `0x92cb0a36dd9dff5dbfa7c5ddc543f6e423c7c9eec00d15e3e2ff541b297023ff` | FINALIZED / FINISHED_WITH_ERROR / code found |
| prod-deposit-too-small | place_bid | `0x1a47de38179da557e48140ff604eea8fc776bab5d0ce8d42af9475e2a55ffd58` | FINALIZED / FINISHED_WITH_ERROR / code found |
| prod-duplicate-bid | place_bid | `0x6f417c75aab01cff9ca7aae655d9ee43207077e6cd8a1acd85a8b1aea7faf6d1` | FINALIZED / FINISHED_WITH_ERROR / code found |
| prod-list-L2 | list_item | `0xc21bdafb2440152278a6b3e145d012ef93870bc20741dcdf59e063442943ffc0` | FINALIZED / FINISHED_WITH_RETURN |
| prod-cancel-L2 | cancel_listing | `0x0240b8038b84edcbfa19266d7fe5f9da048062dff1fe05dfdc5ca4b66c0f2416` | FINALIZED / FINISHED_WITH_RETURN |
| prod-withdraw-A | withdraw | `0x6411115dd85bf9c9e6d15f8c87d24259422bd3c4fe6c8a7e78a61c09df105fff` | FINALIZED / FINISHED_WITH_RETURN |

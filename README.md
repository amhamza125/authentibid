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
4. **Provenance assessment** — after the reveal window, anyone triggers
   assessment. Validators re-fetch the evidence, re-verify the hash, and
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

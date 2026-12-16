# Bought parts: what we know about them

Facts about parts the folding board buys, read from their makers and sellers: `listings.json` in each folder (the listing's address, the
figures we use and short quotes), and `HD75/mounting-inspection.pdf` (our own drawing).

## Files we do not ship

Some files the example uses belong to their makers, so they are not in this repository:

- `Motedis_ALUBR20.step`, the deck bracket's CAD from Motedis. The board's CAD needs it. Fetch it from Motedis with
  `python3 v10/parts/fetch_vendor_parts.py`. The script checks it is the exact file the board was designed with, so the design
  fingerprint and the published check results stay valid.
- The RU85 bearing's catalogue tables and the seller's photos. The review page shows them when they are present and skips them
  otherwise.

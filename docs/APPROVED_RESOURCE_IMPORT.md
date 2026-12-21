# Approved resource-listing import

The website already has a source-verified, bilingual resource inventory and
validator. `scripts/approved_resource_import.py` adds a deterministic staging
step for that inventory, without introducing a second resource database.

## Contract (private input; public data output)

The Book Factory should construct a candidate from independently checked public
facts using the current inventory's organization and placement field sets:

- `schema`: `kidney-resource-candidate-v1`
- `organization`: exactly the existing organization schema
- `placement`: exactly the existing placement schema, with status `verified`,
  accurate destination language, official source and recent checked date.

Foyer must display the exact candidate and its digest from
`payload_digest(candidate)`. The trusted Python decision reader should export
a **private** approval envelope only after verifying the owner's exact tap:

- `schema`: `kidney-resource-approval-v1`
- `scope`: `resource_listing` (never reply approval, batch approval, or generic
  correspondence acknowledgment)
- `decision`: `approve`
- `payload_sha256`: the digest that was displayed at approval
- `approved_at`: timestamp with timezone
- `approval_id`: identifier from the decision store.

The importer assumes the reader is trusted; it does **not** authenticate
free-standing JSON files. Do not let mail, model-generated data, or a writable
queue manufacture an approval. Do not put the envelope, email, contacts, card
IDs or CRM data into Git. The public inventory receives only its existing
organization and placement fields.

## Local dry run

```sh
python3 scripts/approved_resource_import.py \
  --inventory data/kidney-resource-placements.json \
  --candidate /private/state/resource-candidate.json \
  --approval /private/state/resource-approval.json
```

Include `--output /private/state/staged-resources.json` to produce a fresh
validated staged inventory. The importer does not overwrite existing files,
alter the canonical inventory, call the network, send email or publish. It
refuses source verification more than 30 days old, nonofficial or tracking
URLs, changed approved content, and conflicts with existing organization,
placement, or destination identities; exact repeats are idempotent.

## Remaining integration

1. Wire the trusted Foyer decision reader and official source verification
   (including reachability, redirects, language and relevance) to the exact
   candidate envelope; keep private inputs on the host. URL shape checks alone
   do not establish a real public resource or protect a future fetcher against
   DNS rebinding.
2. Finish the existing bilingual directory generator and navigation work
   (Issue #17) and release baseline; do not create a second website directory.
3. On a confirmed exact listing approval, stage against latest website main,
   validate regenerated English and Spanish pages and use the existing
   GitHub release lane. Keep live publishing disabled until that lane and
   its authority are verified.
4. Verify both public pages actually contain the approved destination; only
   then mark the private candidate complete (with the publication commit and
   read-back result). On failure keep it open and retry idempotently; report
   issues rather than silently editing approved data.

Local tests:

```sh
python3 -m unittest discover -s tests -p 'test_*resource*.py'
python3 scripts/check_resource_data.py data/kidney-resource-placements.json
```

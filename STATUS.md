# Commonweave Status

Last verified: 2026-05-04T01:43:40.715Z

## Framework
- Core docs are present in `C:\Users\simon\.openclaw\workspace\commonweave`.
- Current operational priority: truthfulness and loop closure, not more prose.

## Directory
- Canonical DB path: `C:\Users\simon\.openclaw\workspace\commonweave\data\commonweave_directory.db`
- Current verification: **not found** in `C:\Users\simon\.openclaw\workspace`, `C:\Users\simon\code`, or `C:\Users\simon\_archive` during this pass.
- Org count: **not verified**.
- Country count: **not verified**.
- Warning: do not repeat the old `25,837 orgs / 61 countries` claim publicly until the DB is restored and `directory-health.js` verifies it.
- Verification command: `node C:\Users\simon\.openclaw\workspace\commonweave\tools\directory-health.js`

## Outreach
- Canonical ledger: `C:\Users\simon\.openclaw\workspace\commonweave\outreach-ledger.json`
- Generated markdown log: `C:\Users\simon\.openclaw\workspace\commonweave\outreach-log.md`
- Current manual outreach state:
  - Decidim: closed/no-response.
  - Open Food Network: closed with comments, review needed.
  - ElectionGuard: open/no-response.
  - Open Source Ecology: open/no-response.
- AlphaWorm draft files in `posted` are marked `posted_file_unverified` until live comments are verified.

## Known broken assumptions
- Commonweave/Ecolibrium naming drift existed in scripts and docs.
- Directory DB path in old tooling pointed at Ecolibrium.
- Scout reports were treating missing directory lookup as a warning, but still emitting directory-candidate language.
- Outreach state was split across manual log, draft history, and posted files.

## Next safe action
1. Review Open Food Network comments and record the learning.
2. Restore or rebuild the directory DB.
3. Run scout only after freshness/channel-fit gates are active.
4. Make one small concrete contribution before any new broad outreach.

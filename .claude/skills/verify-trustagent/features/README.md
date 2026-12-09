# TrustAgent verification map

The maintained recipes for proving TrustAgent's user-visible behavior. Read this index, then the feature file.

## Baseline preconditions

- A run started by `control.py launch` (add `--frontend` for the UI features) and `control.py doctor` printing `HEALTHY`.
- Tenants `acme` and `beta` exist with keys only the helper knows; the DB starts empty.
- Never drive an instance this run did not start.

## Driving conventions

- `C` below means `python .claude/skills/verify-trustagent/control.py`.
- Bodies with Vietnamese text go in a UTF-8 file passed with `--json-file`.
- Assert on the JSON fields named in each recipe (`status`, `violations[].rule`, `missing_facts[].fact`), not on explanation wording.

## Proof and skip reporting

- Save every proving call with `--save <feature>-<step>`.
- A mutation (verify) is proven only together with a second read of the stored row.
- An entry point that could not be reached is reported with the command tried and the missing precondition, never as verified through another path.

## Features

- [Forensics verify](./forensics-verify.md): check one description, get a status, citations or missing-fact questions.
- [B2B audit](./b2b-audit.md): the same check through the integration endpoint.
- [Audit log](./audit-log.md): list, filter and open stored checks, per tenant.
- [Authentication](./authentication.md): API keys, production docs, the open health route.
- [UI proxy](./ui-proxy.md): basic auth, the server-side key, cross-site and size guards.

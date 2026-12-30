---
name: run-tests
description: Run the offline Teddy's Space Adventures demo and stdlib unittest suite, and check that output stays deterministic and free of network or machine-path leaks. Use before committing or when asked to verify the sample.
license: MIT
compatibility: Python 3.11+ standard library only; works offline.
metadata:
  owner: engineering
  version: "1.0"
---

# Run the demo and tests

Use this skill when verifying changes to `space-adventures/` or the shared
knowledge bundle. Everything runs offline with the Python standard library.

## Procedure

1. From the repository root, run the scripted demo:

   ```sh
   python3 space-adventures/demo.py
   ```

   Confirm the output shows, in order: an eligible booking confirmed; backend
   denials for safety and lead time; a high-value booking that needs and then
   receives a simulated supervisor approval; stale and invalid policy
   rejection; a policy change taking effect without a code or skill edit; and
   a reschedule example.

2. Run the test suite:

   ```sh
   python3 -m unittest discover -s space-adventures/tests -v
   ```

   Every test must pass. Do not skip or weaken a test to make a change fit.

3. The test suite includes a repository hygiene test that scans tracked
   files for machine-specific absolute paths and secret-like token prefixes.
   It must pass; the sample uses only synthetic names and `example.invalid`
   URLs.

4. Check `git status` is clean after committing, and confirm no generated
   caches or temporary knowledge copies were committed.

## If something fails

- Import errors: run from the repository root and do not install packages;
  the tests add `space-adventures/src` to `sys.path` themselves.
- Policy validation errors: inspect the concept's `type`, `status`,
  `generated`, `verified`, `stale_after`, and `x-space-*` extension keys
  against `../space-knowledge/README.md`.
- Demo output drift: update the demo or docs only when behaviour intentionally
  changed; do not hard-code policy values in the demo. It reads them through
  the backend.

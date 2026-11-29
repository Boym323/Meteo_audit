
# Audit source reproducibility map

This repository separates reusable audit code and SQL from generated evidence. `scripts/`, `src/meteo_audit/`, and `tests/` contain the checked offline audit helpers, source readers, validators, and tests. `sql/readonly/` contains SELECT-only extraction and comparison queries. `sql/migrations/` and `proposals/` hold reviewable proposals; their presence in Git does not mean that they were applied or that reconstructed values were approved. The versioned checkpoint builders reproduce historical audit checkpoints when their documented, separately archived inputs are available.

Run unit tests with `python3 -m unittest discover -s tests -v` in a dependency-complete environment. Use the project lockfile/environment for additional integration tests; database integration tests require an isolated disposable MariaDB fixture and must not target production. Run `python3 scripts/check_repo_secrets.py` before committing. Never commit `.env`, credentials, internal endpoints, database contents, raw exports, generated report payloads, local run logs, or Codex history.

Source reproducibility does not imply that input archives are present in Git. Their exact identities and restoration requirements belong in the private archive inventory and the storage archival report. Production archive, WeeWX measurements, and approval state remain read-only unless an independently reviewed change authorizes otherwise.

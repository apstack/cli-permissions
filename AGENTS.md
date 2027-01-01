# cli-permissions contributor rules

Read [PROTOCOL.md](PROTOCOL.md) and [CONTRIBUTING.md](CONTRIBUTING.md) first.
This repository owns the schema, reviewed data, test vectors and releases.
Use existing data expressions before extending the protocol. Verify each
variant against the real installation and keep reproducible provenance.
Never copy verified claims or relax a declaration to clear an approval prompt.

- Keep overlay 1.0 and 1.1 frozen. Publish 2.0 with an exact `requires` list.
  Only namespaced metadata can be ignored. An unrecognized execution feature
  closes the affected variant. Never strip fields or restore scanned access.
- Add a semantic specification, validator and conformance cases together.
  Test parsing, actual argv, approval and write checks independently.
- Changes to data alone ship independently. Version the corpus, manifest and
  grammar separately. Keep historical archive bytes and their checksums intact.
- Run CI with `CI_REQUIRE_SCHEMA=1 python3 -m unittest discover -s tests -v`
  and `python3 tools/package-corpus.py --check`. Exercise the candidate with
  CallPact's strict `make check-protocol` and the oldest supported reader's
  `make check-protocol-minimum`. Compare permissions on fresh and upgraded
  installations as described in CONTRIBUTING.
  Never tag or publish as a side effect of verification.

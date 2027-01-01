# Changelog

Corpus releases. A section describes what a consumer can rely on after
updating; the GitHub release adds the machine-readable diff of every overlay
and annotation that changed, because whether to adopt a release is the
consumer's decision.

Version numbers are described in [CONTRIBUTING.md](CONTRIBUTING.md#version-numbers):
the corpus release version is independent of the manifest format version and
the overlay format version.

## [Unreleased]

## [1.0.0] - 2027-01-01

### Compatibility

- Use CallPact 0.21.0 or later for the new rules. The official
  `cli-permissions-schema2.tar.gz` alias carries the current archive.
  `cli-permissions.tar.gz` retains the original v0.2.0 bytes for older readers.
  Pin older Git installations to `v0.2.0` before refreshing.
- Formalize overlay 2.0 with required capabilities, explicit routes, inherited
  options, mandatory attached values and conditional operands. Keep manifest
  format 1.0 and freeze the vocabulary of flat overlays 1.0 and 1.1.
- For local archive refresh on Linux, pass the recorded `file://` URI to
  `--overlays`. A repeated absolute path can report an existing installation
  in CallPact 0.20.0 and 0.21.0. The default HTTPS source is unaffected.

### Coverage

- Add reviewed macOS subsets for Git, gh, Docker, kubectl, Cargo, npm, curl,
  rg and fd. Matching entries close unlisted routes and options.
- Review BSD and GNU grep and sed. Preserve whole-call approval for sed
  scripts. Exclude obsolete `-u` from GNU grep after testing 3.12.

### Permission and verification changes

- Account for Git index writes, branch deletion and npm list network and log
  effects. Preserve attached kubectl dry-run strategies.
- Refuse mixed ripgrep pattern sources and opposing type filters when grouping
  flags could change results. Allow compatible Git diff and rev-parse pairs,
  grep line numbers with only-matching output and ripgrep line numbers with columns.
- Reject global execution lists, invalid triggers and duplicate identities.
  Combine tied host matches conservatively. Wildcard exports ask for scoped
  approvals and writes unless a stricter denial applies.
- Ship portable conformance vectors. Compare effective bindings and generated
  ACLs across clean installs and upgrades. Require a test with a withdrawn
  command and an edited sibling, independent of installed developer tools.

## [0.2.0] - 2026-11-16

### Fixed
- `sort` (Apple and GNU) scopes its approval ceiling to `--output` with
  `approval_flags: ["output"]`. `0.1.1` stated `requires_approval: true` without
  a flag list, which a consumer must read as "every call needs approval", so a
  read-only `sort file` prompted where `0.1.0` had not. The ceiling stays; only
  the calls that send the writing flag reach it.

## [0.1.1] - 2026-11-16

### Fixed
- `sort` (Apple and GNU) states `requires_approval: true`. The ceiling was
  already implied by the approval-flag list, but a verified entry that omits an
  annotation forces a consumer to treat it as unknown, and the corpus rule is to
  state all five. `--compress-program` is still refused at the flag level
  (`risk: executes`), so the executing path is unchanged.
- `find@gnu` lists `-d` in `-prune`'s conflicts as well as in `-d`'s own list.
  `-d` is recorded in the same entry as a synonym of `-depth`, and the conflict
  with `-prune` was already verified behaviourally; only one direction carried
  it. A consumer reading either side now sees the same refusal.

### Changed
- Release assets are named after the repository (`<repo>.tar.gz`), derived from
  `GITHUB_REPOSITORY` in the release workflow. A fork publishes under its own
  name with no consumer configuration. `tools/package.sh` is the local entry
  point; `--asset-name` overrides the derived name.

## [0.1.0] - 2026-11-16

First tagged release. 44 reviewed entries across 22 commands, covering the
POSIX core and `sed` in their BSD, GNU and Apple variants.

- Manifest format `1.0`, overlay formats `1.0` and `1.1`. Format `1.1` adds
  explicit native-shim capabilities; only the reviewed BSD `cat`/`head`/`ls`
  entries currently declare order independence, and they match macOS only.
- Every `confidence: verified` entry carries a `provenance` block with a
  re-runnable command and a digest-pinned environment.
- Published as `cli-permissions-v0.1.0.tar.gz` with a `.sha256` sidecar, plus
  the stable alias `cli-permissions.tar.gz` for
  `releases/latest/download/`. The archive is not a permission grant: it
  describes commands, and installing it neither installs binaries nor widens
  access by itself.

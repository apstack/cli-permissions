# overlays/

The corpus. One JSON file per `(command, variant)`, named
`<command>@<variant>.json`.

CallPact loads these files from installed corpora, configured `overlay_dirs`
and personal overrides in `~/.callpact/overlays/`. See the
[protocol](../PROTOCOL.md) for the overlay 2.0 contract and the
[contributor guide](https://github.com/apstack/cli-permissions/blob/main/CONTRIBUTING.md)
for the verification procedure.

## What a consumer loses without this

An earlier measurement with the predecessor CLI (`apexe`) compared scans
of `tail` with and without the corpus.

| | with the corpus | without |
|---|---|---|
| flags | 10 | 9 |
| `readonly` | `true` | `false` |
| `long_running` on `-f` | present | **gone** |
| `conflicts_with` | present | **gone** |

Heuristic scanning recovers the flag names and little else. `conflicts_with` and
`long_running` have no other source at all — no `--help` or man page format
states either machine-readably, which is the reason overlays exist.

What does *not* degrade is the safety-critical half: name-based inference still
marks `rm` destructive and approval-requiring, and `tail`'s `readonly` fails
toward `false` rather than away from it. So a consumer without the corpus is
less precise, not less careful.

## Reading a file

Each carries the command's flags, mutual exclusions, operand placement, the five
behavioural annotations, and a `provenance` block whose `command` can be re-run
verbatim. The format is defined by
[`tool-overlay.schema.json`](../schemas/tool-overlay.schema.json);
[the consumer guide](https://github.com/apstack/callpact/blob/main/docs/overlay-consumers.md)
explains how to read one without CallPact.

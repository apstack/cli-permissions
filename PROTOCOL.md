# Overlay protocol 2.0

This repository owns the [wire schema](schemas/tool-overlay.schema.json),
semantic rules and [portable cases](conformance). A consumer interprets
the data under its own ACL, approval and path policy. No document grants access
or authorizes running code during installation.

## Compatibility

Formats 1.0 and 1.1 are frozen at the v0.2.0 vocabulary, including the
historical flag-scoped annotations and parsed tails. Keep existing semantics
when reading these formats. The earlier routed 2.0 preview was local only.
Release 1.0.0 formalizes overlay 2.0 and retains manifest format 1.0.

Every published 2.0 file declares a unique `requires` array containing
exactly the features used, including an empty array when none are needed.
The packager derives and checks this set. A local preview without the key
can use only grammar already understood by the reader. No consumer version
or product name belongs in an overlay.

| Feature | Meaning |
|---|---|
| `routes` | A nonempty `commands` list opens exactly the declared paths. An empty path denotes the root. Never carry scanner descendants through an admitted parent. |
| `global-flags` | Inherit `global_flags` before subcommands. Keep root-local options separate. |
| `attached-values` | A mandatory long value marked `value_attached` must use `--name=value`. Reject bare and separated forms. |
| `conditional-operands` | Resolve `omitted_with` against route-local flag spellings and aliases. If present, omit the optional first scalar and check all operands as the following variadic paths. Reject a structured input that supplies both. |
| `independent-writes` | `write_policy: always` requires `readonly: false`, excludes a nonempty `writes_with` and checks every call at write strength. |

Use `approval_flags` for the effective schema properties that trigger approval.
Validate unique trigger names after combining inherited flags, route flags
and operands. Follow flag aliases through merge-time property renames. If
identity becomes ambiguous, require approval or write checks unconditionally
for the affected trigger. Resolve conflicts against the same route's spelling
aliases. Keep `exec_list` on its own route with a parsed tail and an approval
ceiling. Global flags cannot declare it.
A nonempty approval list establishes a ceiling even without a separate
boolean. Wildcard policies must ask for conditional approval or write access
unless already denied. Combine variants using the strictest verdict,
including every equally strong host match. Reject duplicate command and
variant pairs before selection. An explicit
nonempty `writes_with` gives write triggers. Without a write policy or explicit
write list, preserve the historical inheritance from `approval_flags`.
`computes_paths` describes implicit paths and affects child admission.
For a command with implicit writes and conditional approval, declare
`write_policy: always`. Reviewers must check the behavior without each flag.

Only `metadata` keys starting with `x-` and a nonempty suffix are inert.
Keep their values out of execution, probes, trust decisions and policy.
An extension that changes behavior needs a named requirement, schema and
consumer tests. Never reinterpret a published requirement. Breaking a core
meaning requires a new format and a major corpus release.

## Reader algorithm

1. Validate the manifest and envelope before interpreting the body. The stable
   identity is command plus variant. Reject duplicates within a snapshot
   even when one entry requires an unknown feature. Reject a malformed identity, unsupported
   format or damaged package before replacing a working installation.
   Check the type and uniqueness of requirements before skipping any future
   semantics. A malformed local declaration cannot enable scanner fallback.
2. If a required capability is unknown, disable that variant. Do not probe
   its declared commands, merge a weaker overlay, or fall back to scanner
   grammar. Continue with independent variants. A wildcard exporter that
   cannot isolate the command safely must refuse an incomplete policy.
3. For understood documents validate all fields, spelling references and
   route uniqueness. Unexpected execution fields are errors. Check that
   required features cover the semantics used. Apply matching and route
   boundaries before policy. Refresh or retire generated bindings on change.
4. Bind typed arguments and perform admission checks before execution.
   Preserve argv meaning. Refuse combinations whose order cannot be represented.

## Conformance

Each JSON file has one synthetic overlay and a nonempty list of cases.
`argv` omits the executable. `path` is the selected route, defaulting to
the root. `input` is the exact typed object. `rendered` optionally verifies
reconstruction. `write` selects write-strength checks. `approval` is the
trigger before caller-specific policy. `reject` requires refusal. Fixtures
are inert and independent of installed CLI versions. Include acceptance and
refusal cases when a grammar changes. Run them with the implementation and
the minimum supported reader before publishing. Development must understand
every entry. The minimum reader skips only vectors isolated by an unknown
requirement and must refuse the corresponding variant. Keep independent
baseline cases runnable when introducing future semantics.

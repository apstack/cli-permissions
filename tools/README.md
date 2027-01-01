# tools/

## `derive-permissions.py`

This Python reference consumer turns overlays into agent permission rules
using the standard library. It works independently of CallPact. See the
[protocol](../PROTOCOL.md), [schema](../schemas/tool-overlay.schema.json)
and [consumer guide](https://github.com/apstack/callpact/blob/main/docs/overlay-consumers.md).
The report identifies skipped files and policy choices on stderr.

```bash
python3 tools/derive-permissions.py <overlay-dir> --format report
python3 tools/derive-permissions.py <overlay-dir> --format claude   # .claude/settings.json
python3 tools/derive-permissions.py <overlay-dir> --format agents   # .agents/permissions.json
```

### What it demonstrates

Selection is the part worth checking, because it is where a naive consumer goes
wrong. On the same macOS host, with the same command name:

```
$ derive-permissions.py ./overlays --format report | grep sed
sed  bsd  deny  macos macOS 26.5.2, checked 2026-09-05

$ PATH="/opt/homebrew/opt/gnu-sed/libexec/gnubin:$PATH" derive-permissions.py … | grep -A3 sed
sed  gnu  deny  sed 4.9, checked 2026-09-05
                - destructive
                - open_world: leaves this machine or runs another program
                - writes to disk via operand <input-file>
```

Every path and platform signal still says BSD; only running the declared probe
tells them apart, and only the GNU variant is `open_world` — its `s///e` runs
the replacement as a shell command, which BSD sed rejects outright. A consumer
that matched on platform alone would have got that backwards.

### Checking all variants

For version 1.0.0, `--format agents --all-variants` combines 54 entries
into 31 command rules. The exporter uses the strictest verdict for matching
variants, including ties in host selection. See the
[consumer guide](https://github.com/apstack/callpact/blob/main/docs/overlay-consumers.md)
for the distinction between annotations and consumer policy.

### One confirmed limitation of `.agents/permissions.json`

The vendor-neutral permission format keys a rule on `(tool, pattern, tier)` and
has **no place for the variant**. BSD `sed` and GNU `sed` differ on `open_world`
and on whether `-i` takes a mandatory argument, and both collapse into one rule.
The exporter emits the stricter of the two and says so on stderr rather than
silently picking one.

The reference consumer accepts overlay formats 1.0, 1.1 and 2.0. A wildcard cannot express
a route boundary, so routed tools export as ask or deny. Native-shim
capabilities are retained as data and do not alter its permission derivation.
Run regression tests from the repository root with:

```bash
python3 -m unittest discover -s tests -v
```

## Release checks

The reference consumer and packager use `overlay_protocol.py` and the local
schema to check execution fields. Use the tools from the checkout together.
Reports identify skipped documents. Machine policy exports fail if a document
was skipped, so a wildcard cannot include an unsupported variant.

Use `release-assets.py` to prepare checksummed aliases and `check-consumer.py`
to exercise installation and recovery in a temporary home. See the
[compatibility matrix](../CONTRIBUTING.md#compatibility-matrix).

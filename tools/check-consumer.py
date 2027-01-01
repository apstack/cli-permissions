"""Check the two official archive aliases with a real, isolated CallPact binary."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def bindings(directory: Path) -> dict[str, bytes]:
    files = {p.name: p.read_bytes() for p in directory.glob("*.binding.yaml")}
    if not files:
        raise RuntimeError("init produced no bindings")
    return files


def environment(home: Path) -> dict[str, str]:
    return {"HOME": str(home), "PATH": f"{home}/bin:/usr/bin:/bin", "LANG": "C"}


def refresh_args(report: dict, source: Path) -> tuple[str, ...]:
    """Replay the recorded archive URI after installing from a local path."""
    corpus, = report["corpora"]
    uri = source.resolve(strict=True).as_uri()
    if corpus["repository"] != uri:
        raise RuntimeError(f"Unexpected installed archive source: {corpus['repository']}")
    return "init", "--offline", "--overlays", uri, "--refresh"


def fixture_archive(source: Path, legacy: bool) -> None:
    """A fixed upgrade with a removed command and siblings of different risk."""
    def route(path, **overrides):
        annotations = dict(readonly=True, destructive=False, open_world=False,
                           requires_approval=False, idempotent=True)
        annotations.update(overrides)
        return dict(path=path, annotations=annotations,
                    flags=[dict(long="--ready", type="boolean", description="Test operation")])

    with tarfile.open(source, "w:gz") as archive:
        def add(name, data):
            content = json.dumps(data).encode()
            member = tarfile.TarInfo("rules/" + name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))

        add("manifest.json", dict(schema_version="1.0", name="rules", description="Test rules",
                                  overlay_directory="overlays", version="0.2.0" if legacy else "1.0.0"))
        for command in (["cpreview", "cpwithdraw"] if legacy else ["cpreview"]):
            doc = dict(command=command, variant="unknown", mode="authoritative", confidence="low",
                       short_flag_bundling=False, streaming_stdin_safe=False, cross_flag_ordering=False)
            if legacy:
                root = route([])
                del root["path"]
                doc.update(schema_version="1.1", **root)
            else:
                doc.update(schema_version="2.0", requires=["routes"], commands=[
                    route([]), route(["remote"], open_world=True),
                    route(["write"], readonly=False),
                    route(["approve"], requires_approval=True, approval_flags=["ready"]),
                ])
            add(f"overlays/{command}.json", doc)


def verify_inventory(report: dict, expected: set[str], native: set[str],
                     retired: set[str], preserved: set[str]) -> None:
    actual = set(bindings(Path(report["bindings_dir"])))
    if (actual != {f"{name}.binding.yaml" for name in expected}
            or set(report["native_ready"]) != native or set(report["retired"]) != retired
            or set(report["written"]) != expected - preserved
            or set(report["preserved"]) != preserved):
        raise RuntimeError(f"Binding inventory mismatch: {actual=} {report=}")


def generated_targets(report: dict) -> list[str]:
    # These clean homes contain only the reader's generated YAML. Include
    # unreachable and duplicate targets that acl explain alone cannot detect.
    return sorted(line.strip() for line in Path(report["acl"]).read_text().splitlines()
                  if line.strip().startswith("- cli."))


def explain(binary: Path, home: Path, module: str, caller: str) -> str:
    proc = subprocess.run([binary, "acl", "explain", module, "--caller", caller],
                          cwd=home, env=environment(home), capture_output=True,
                          check=True, text=True, timeout=30)
    lines = proc.stdout.splitlines()
    # Generated rule positions can change when a group becomes empty.
    return lines[0] + " " + lines[1].split(": ", 1)[-1]


def check_fixture(home: Path, binary: Path, reader: Path, run) -> None:
    (home / "bin").mkdir(parents=True)
    for name in ("cpreview", "cpwithdraw"):
        tool = home / "bin" / name
        tool.write_text(f'#!/bin/sh\necho "{name} 1.0"\n')
        tool.chmod(0o755)
    source = home / "rules.tar.gz"
    args = ("init", "--offline", "--overlays", str(source))
    fixture_archive(source, True)
    old = run(*args, reader=reader, work=home)
    if set(old["written"]) != {"cli.cpreview", "cli.cpwithdraw"}:
        raise RuntimeError(f"Missing legacy fixture: {old}")
    refresh = refresh_args(old, source)
    fixture_archive(source, False)
    expected = {"cli.cpreview", "cli.cpreview.remote", "cli.cpreview.approve", "cli.cpreview.write"}
    for edited in (False, True):
        report = run(*refresh, work=home)
        verify_inventory(report, expected, expected, set() if edited else {"cli.cpwithdraw"},
                         {"cli.cpreview.remote"} if edited else set())
        if "- cli.cpwithdraw" in generated_targets(report):
            raise RuntimeError("Retired command still has a generated ACL target")
        for caller in ("local", "@external"):
            for suffix, allowed, approval in [
                ("", True, False), ("remote", False, False),
                ("write", caller == "local", False), ("approve", True, False),
                ("approve --ready", True, True),
            ]:
                argv = ["cpreview", *suffix.split()]
                module = "cli." + ".".join(argv[:2])
                expected_verdict = (allowed, "allowed" if allowed else "denied", approval)
                if decision(binary, home, caller, module, argv) != expected_verdict:
                    raise RuntimeError(f"Unexpected {caller} decision for {argv}, {edited=}")
        binding = Path(report["bindings_dir"]) / "cli.cpreview.remote.binding.yaml"
        if edited:
            if binding.read_bytes() != custom:
                raise RuntimeError("Refresh replaced the edited sibling")
        else:
            original = binding.read_bytes()
            custom = original.replace(b"Test operation", b"Custom label")
            if custom == original:
                raise RuntimeError("Missing flag description in fixture")
            binding.write_bytes(custom)
    print("Verified withdrawal, edited sibling, local and external access, and conditional approval")


def decision(binary: Path, home: Path, caller: str, module: str, argv: list[str]) -> tuple:
    process = subprocess.run(
        [binary, "exec", "--dry-run", "--as", caller, "--", *argv], cwd=home,
        env=environment(home), capture_output=True, text=True, timeout=30,
    )
    verdict = json.loads(process.stdout)
    if verdict["module_id"] != module or (module == "cli.git.fetch"
                                          and verdict["acl_decision"] != "denied"):
        raise RuntimeError(f"Unexpected decision for {module}: {verdict}")
    if (process.returncode == 0) != verdict["valid"]:
        raise RuntimeError(f"Unexpected dry-run exit status for {module}: {process.returncode}")
    return verdict["valid"], verdict["acl_decision"], verdict["approval_required"]


def decisions(binary: Path, home: Path, written: list[str]) -> dict:
    probes = {
        "cli.cat": ["cat", "sample.txt"],
        "cli.git.fetch": ["git", "fetch"],
        "cli.git.commit": ["git", "commit", "-m", "test"],
        "cli.git.push": ["git", "push"],
        "cli.git.status": ["git", "status"],
        "cli.grep": ["grep", "-no", "b", "sample.txt"],
    }
    result = {}
    (home / "sample.txt").write_text("bb")
    for module in sorted(written):
        for caller in ("local", "@external"):
            result[module, caller] = explain(binary, home, module, caller)
            if module in probes:
                result[module, caller, "argv"] = decision(binary, home, caller, module, probes[module])
    return result


def checked_report(result: subprocess.CompletedProcess) -> dict:
    if result.returncode:
        try:
            report = json.loads(result.stdout)
        except json.JSONDecodeError:
            report = {}
        failures = [tool for tool in report.get("tools", []) if tool["status"] == "failed"]
        raise RuntimeError(f"{result.args[1]} exited {result.returncode}: {result.stderr.strip()} "
                           f"failed tools={failures}, warnings={report.get('warnings', [])}")
    return json.loads(result.stdout)


def check(home: Path, binary: Path, legacy: Path, current: Path, legacy_reader: bool,
          previous_reader: Path | None = None) -> None:
    def run(*args: str, failure: str | None = None, reader=binary, work=home):
        result = subprocess.run(
            [reader, *args, "--format", "json"], cwd=work, timeout=180,
            env=environment(work),
            check=False, capture_output=True, text=True,
        )
        if failure is not None:
            if not result.returncode or failure not in result.stderr:
                raise RuntimeError(f"Expected refusal containing {failure!r}: {result}")
            return None
        return checked_report(result)

    source = home / "snapshot.tar.gz"
    init = ("init", "--offline", "--overlays", str(source))

    def verify(report: dict, version: str) -> str:
        corpus, = report["corpora"]
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if (corpus["manifest"]["version"] != version or corpus["commit"] != digest
                or not corpus["overlay_count"]):
            raise RuntimeError(f"Incorrect installed corpus: {corpus}")
        return corpus["snapshot"]

    source.write_bytes(legacy.read_bytes())
    report = run(*init, reader=previous_reader or binary)
    refresh = refresh_args(report, source)
    original = set(report["written"])
    previous = verify(report, "0.2.0")
    source.write_bytes(current.read_bytes())
    if legacy_reader:
        reason = "outside the supported range"
    else:
        report = run(*refresh)
        version = json.loads((ROOT / "manifest.json").read_text())["version"]
        if previous == verify(report, version):
            raise RuntimeError("Refresh kept the frozen snapshot")
        if previous_reader:
            fresh = home / "fresh"
            fresh.mkdir()
            baseline = run(*init, work=fresh)
            verify(baseline, version)
            ids = set(baseline["written"])
            native = set(baseline["native_ready"])
            verify_inventory(baseline, ids, native, set(), set())
            verify_inventory(report, ids, native, original - ids, set())
            if generated_targets(report) != generated_targets(baseline):
                raise RuntimeError("Upgrade changed generated ACL targets")
            expected = decisions(binary, fresh, baseline["written"])
            actual = decisions(binary, home, report["written"])
            if expected != actual:
                raise RuntimeError(f"Upgrade changed permissions: {expected=} {actual=}")
            print(f"{previous_reader} -> {binary}: identical decisions for {len(ids)} modules")
            check_fixture(home / "fixture", binary, previous_reader, run)
        source.write_bytes(b"corrupt archive")
        reason = "Cannot unpack"
    directory = Path(report["bindings_dir"])
    before = bindings(directory)
    policy = Path(report["acl"]).read_bytes()
    installed = run("corpus", "list")
    run(*refresh, failure=reason)
    if (installed != run("corpus", "list") or before != bindings(directory)
            or policy != Path(report["acl"]).read_bytes()):
        raise RuntimeError("Failed refresh replaced working data")
    if not (home / ".callpact/corpora/packages" / report["corpora"][0]["name"]
            / report["corpora"][0]["snapshot"] / "overlays").is_dir():
        raise RuntimeError("Failed refresh lost the installed snapshot")
    print(f"{binary}: verified {installed[0]['version']} and preserved {len(before)} bindings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer", type=Path, required=True)
    parser.add_argument("--legacy", type=Path, default=ROOT / "dist/cli-permissions.tar.gz")
    parser.add_argument("--current", type=Path, default=ROOT / "dist/cli-permissions-schema2.tar.gz")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--legacy-reader", action="store_true")
    mode.add_argument("--previous", type=Path, help="Install the frozen alias with this older reader")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp), args.consumer.resolve(), args.legacy, args.current, args.legacy_reader,
              args.previous.resolve() if args.previous else None)

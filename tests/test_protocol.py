"""Consumer-neutral contract checks for every release."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from test_corpus import CONSUMER, json_schema_test

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = runpy.run_path(str(ROOT / "tools/overlay_protocol.py"))
PACKAGING = runpy.run_path(str(ROOT / "tools/package-corpus.py"))
check = PROTOCOL["check_contract"]


class ProtocolTests(unittest.TestCase):
    def test_refresh_reuses_the_installed_archive_uri(self):
        refresh = runpy.run_path(str(ROOT / "tools/check-consumer.py"))["refresh_args"]
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "sample file.tar.gz"
            source.touch()
            uri = source.resolve().as_uri()
            report = {"corpora": [{"repository": uri}]}
            self.assertEqual(refresh(report, source),
                             ("init", "--offline", "--overlays", uri, "--refresh"))
            report["corpora"][0]["repository"] = uri + "/"
            with self.assertRaises(RuntimeError):
                refresh(report, source)


    def test_reader_failure_reports_the_tool_and_reason(self):
        checked = runpy.run_path(str(ROOT / "tools/check-consumer.py"))["checked_report"]
        failure = dict(command="fixture", status="failed", detail="invalid declaration")
        result = subprocess.CompletedProcess(["reader", "init"], 1, json.dumps({"tools": [failure]}),
                                             "scan failed")
        with self.assertRaisesRegex(RuntimeError, "scan failed.*fixture.*invalid declaration"):
            checked(result)
        result.stdout = ""
        with self.assertRaisesRegex(RuntimeError, "scan failed"):
            checked(result)


    def test_upgrade_gate_rejects_binding_or_report_drift(self):
        verify = runpy.run_path(str(ROOT / "tools/check-consumer.py"))["verify_inventory"]
        with tempfile.TemporaryDirectory() as tmp:
            binding = Path(tmp) / "cli.current.binding.yaml"
            binding.write_text("current")
            report = dict(bindings_dir=tmp, written=["cli.current"], native_ready=["cli.current"],
                          preserved=[], retired=["cli.old"])
            expected = ({"cli.current"}, {"cli.current"}, {"cli.old"}, set())
            verify(report, *expected)
            for key in ("native_ready", "retired", "preserved", "written"):
                with self.subTest(key=key), self.assertRaises(RuntimeError):
                    verify({**report, key: ["cli.unexpected"]}, *expected)
            (Path(tmp) / "cli.old.binding.yaml").write_text("old")
            with self.assertRaises(RuntimeError):
                verify(report, *expected)

    def test_upgrade_gate_detects_unreachable_and_duplicate_acl_targets(self):
        targets = runpy.run_path(str(ROOT / "tools/check-consumer.py"))["generated_targets"]
        with tempfile.TemporaryDirectory() as tmp:
            policy = Path(tmp) / "acl.yaml"
            report = {"acl": str(policy)}
            policy.write_text("  targets:\n  - cli.current\n")
            original = targets(report)
            self.assertEqual(original, ["- cli.current"])
            for extra in ["cli.retired", "cli.current"]:
                policy.write_text(f"  targets:\n  - {extra}\n  - cli.current\n")
                self.assertNotEqual(original, targets(report))


    @json_schema_test
    def test_vectors_cover_the_declared_capabilities(self):
        import jsonschema
        schema = json.loads((ROOT / "schemas/tool-overlay.schema.json").read_text())
        validator = jsonschema.Draft202012Validator(schema)
        capabilities = set()
        versions = set()
        for file in (ROOT / "conformance").glob("*.json"):
            vector = json.loads(file.read_text())
            overlay = vector["overlay"]
            validator.validate(overlay)
            PACKAGING["validate_routes"](overlay, file.name)
            check(overlay, publishing=True)
            capabilities.update(overlay.get("requires", []))
            versions.add(overlay["schema_version"])
            self.assertTrue(vector["cases"])
            for case in vector["cases"]:
                self.assertIsInstance(case["argv"], list)
                if not case.get("reject"):
                    self.assertIsInstance(case["approval"], bool)
                    self.assertIsInstance(case["write"], bool)
                    self.assertIsInstance(case["input"], dict)
        self.assertEqual(versions, {"1.0", "1.1", "2.0"})
        self.assertEqual(capabilities, PROTOCOL["CAPABILITIES"])
        self.assertEqual(capabilities, set(schema["properties"]["requires"]["items"]["enum"]))

    def test_all_published_features_are_declared_exactly(self):
        for file in (ROOT / "overlays").glob("*.json"):
            doc = json.loads(file.read_text())
            check(doc, publishing=True)
            if doc["schema_version"] == "2.0":
                del doc["requires"]
                with self.assertRaises(ValueError):
                    check(doc, publishing=True)

    def test_metadata_and_executable_extensions_are_separate(self):
        doc = json.loads((ROOT / "conformance/compatibility.json").read_text())["overlay"]
        check(doc)
        for bad in (dict(doc, requires=["future"]), dict(doc, requires=["routes", "routes"]),
                    dict(doc, metadata={"readonly": True}), dict(doc, schema_version="1.1"),
                    dict(doc, annotations={"write_policy": "always", "readonly": True}),
                    dict(doc, annotations={"write_policy": "always", "readonly": False,
                                           "writes_with": ["verbose"]})):
            with self.assertRaises(ValueError):
                check(bad)

    def test_wildcard_exports_ask_for_conditional_approval_or_writes(self):
        base = json.loads((ROOT / "conformance/compatibility.json").read_text())["overlay"]
        for key in ("approval_flags", "writes_with"):
            doc = dict(base, annotations=dict(readonly=True, destructive=False, open_world=False,
                                              **{key: ["verbose"]}))
            check(doc, publishing=True)
            verdict = CONSUMER.derive(doc)
            self.assertEqual(verdict.tier, "ask")
            verdicts = [verdict, CONSUMER.Verdict("safe", "gnu", "allow")]
            rules = json.loads(CONSUMER.emit_claude(verdicts))["permissions"]
            self.assertEqual(rules["allow"], [])
            self.assertEqual(rules["ask"], ["Bash(safe:*)"])
            self.assertIn('"ask"', CONSUMER.emit_agents(verdicts))
            doc["annotations"]["destructive"] = True
            self.assertEqual(CONSUMER.derive(doc).tier, "deny")

    def test_effective_route_properties_and_conflicts(self):
        doc = json.loads((ROOT / "conformance/routes.json").read_text())["overlay"]
        route = doc["commands"][0]
        route["annotations"] = {"approval_flags": ["context"], "writes_with": ["format"]}
        route["flags"][0]["conflicts_with"] = ["--context"]
        doc["global_flags"][0]["conflicts_with"] = ["--format"]
        check(doc, publishing=True)
        for field in ("approval_flags", "writes_with"):
            with self.assertRaisesRegex(ValueError, field):
                check(dict(doc, commands=[dict(route, annotations={field: ["typo"]})]), publishing=True)
        for bad in ({"long": "--context"}, {"long": "--format", "conflicts_with": ["--other"]}):
            with self.assertRaises(ValueError):
                check(dict(doc, commands=[dict(route, flags=[bad])]), publishing=True)

    def test_reference_export_rejects_partial_policies(self):
        doc = json.loads((ROOT / "conformance/compatibility.json").read_text())["overlay"]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "safe.json").write_text(json.dumps(doc))
            for patch in ({"requires": ["future"]}, {"future_rule": True},
                          {"annotations": {"readonly": True, "future_rule": True}},
                          {"flags": [{"long": "--verbose", "new_behavior": True}]}):
                (directory / "future.json").write_text(json.dumps(dict(doc, command="new", **patch)))
                for mode in ("claude", "agents", "report"):
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "tools/derive-permissions.py"), tmp,
                         "--format", mode, "--all-variants"],
                        text=True, capture_output=True, check=False,
                    )
                    self.assertIn("future.json", result.stderr)
                    if mode == "report":
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertIn("safe", result.stdout)
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn("Refusing incomplete policy", result.stderr)
                        self.assertEqual(result.stdout, "")

    def test_release_aliases_never_relabel_current_data_as_legacy(self):
        import hashlib
        prepare = runpy.run_path(str(ROOT / "tools/release-assets.py"))["prepare"]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            current = directory / "rules-v1.0.0.tar.gz"
            current.write_bytes(b"current")
            old = directory / "old.tar.gz"
            old.write_bytes(b"legacy")
            with self.assertRaises(ValueError):
                prepare(directory, "rules", "1.0.0", old)
            self.assertFalse((directory / "rules.tar.gz").exists())
            prepare.__globals__["LEGACY_SHA256"] = hashlib.sha256(b"legacy").hexdigest()
            prepare(directory, "rules", "1.0.0", old)
            self.assertEqual((directory / "rules.tar.gz").read_bytes(), b"legacy")
            self.assertEqual((directory / "rules-schema2.tar.gz").read_bytes(), b"current")
            for sidecar in directory.glob("*.sha256"):
                digest, name = sidecar.read_text().split()
                self.assertEqual(digest, hashlib.sha256((directory / name).read_bytes()).hexdigest())

    @json_schema_test
    def test_global_exec_list_is_not_a_route_local_parent_gate(self):
        import jsonschema
        doc = json.loads((ROOT / "conformance/globals.json").read_text())["overlay"]
        doc["global_flags"][0]["exec_list"] = True
        with self.assertRaises(ValueError):
            check(doc, publishing=True)
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.Draft202012Validator(PROTOCOL["SCHEMA"]).validate(doc)

    def test_policy_exports_reject_duplicates_and_choose_strictest_host_tie(self):
        base = json.loads((ROOT / "conformance/compatibility.json").read_text())["overlay"]
        for duplicate in [False, True]:
            for first in [False, True]:
                with tempfile.TemporaryDirectory() as tmp:
                    for index, destructive in enumerate([first, not first]):
                        doc = dict(base, variant="bsd" if duplicate or index else "gnu",
                                   annotations=dict(readonly=not destructive, destructive=destructive,
                                                    open_world=False, requires_approval=False))
                        Path(tmp, f"{index}.json").write_text(json.dumps(doc))
                    for mode in ["agents", "claude"]:
                        for extra in [[], ["--all-variants"]]:
                            result = subprocess.run(
                                [sys.executable, "-B", str(ROOT / "tools/derive-permissions.py"),
                                 tmp, "--format", mode, *extra], text=True, capture_output=True)
                            if duplicate:
                                self.assertNotEqual(result.returncode, 0)
                                self.assertIn("duplicate", result.stderr)
                                self.assertEqual(result.stdout, "")
                            else:
                                self.assertEqual(result.returncode, 0, result.stderr)
                                policy = json.loads(result.stdout)
                                if mode == "agents":
                                    self.assertEqual(policy["rules"][0]["tier"], "deny")
                                else:
                                    self.assertEqual(policy["permissions"]["deny"], ["Bash(safe:*)"])
                                    self.assertFalse(policy["permissions"]["allow"])

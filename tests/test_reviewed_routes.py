"""Contract checks for the reviewed developer command subsets."""
import json
from pathlib import Path
import unittest


OVERLAYS = Path(__file__).resolve().parents[1] / "overlays"


def load(name):
    return json.loads((OVERLAYS / f"{name}.json").read_text(encoding="utf-8"))


def routes(name):
    return {tuple(route["path"]): route for route in load(name)["commands"]}


class ReviewedRouteTests(unittest.TestCase):
    def test_reviewed_routes_declare_symmetric_conflicts(self):
        for file in OVERLAYS.glob("*.json"):
            doc = load(file.stem)
            if doc.get("cross_flag_ordering") is not False:
                continue
            for route in doc.get("commands", [doc]):
                with self.subTest(file=file.name, path=route.get("path")):
                    flags = doc.get("global_flags", []) + route.get("flags", [])
                    aliases = {f[k]: f for f in flags for k in ("short", "long") if k in f}
                    for flag in flags:
                        for peer in flag.get("conflicts_with", []):
                            own = {flag.get("short"), flag.get("long")} - {None}
                            self.assertTrue(own.intersection(aliases[peer].get("conflicts_with", [])))

    def test_rg_rejects_reordering_pattern_sources(self):
        flags = {f.get("short"): f for f in load("rg@unknown")["flags"]}
        for first, second in [("-e", "-f"), ("-f", "-e")]:
            self.assertTrue(flags[first]["repeatable"])
            self.assertIn(second, flags[first].get("conflicts_with", []))

    def test_git_accepts_order_independent_pairs(self):
        for variant in ["apple", "unknown"]:
            git = routes("git@" + variant)
            for route, first, second in [
                ("diff", "--stat", "--numstat"),
                ("rev-parse", "--verify", "--short"),
                ("rev-parse", "--verify", "--abbrev-ref"),
            ]:
                flags = {f.get("long"): f for f in git[(route,)]["flags"]}
                self.assertNotIn(second, flags[first].get("conflicts_with", []))
                self.assertNotIn(first, flags[second].get("conflicts_with", []))

    def test_kubectl_dry_run_uses_attached_strategy(self):
        for command in ("apply", "delete"):
            route = routes("kubectl@unknown")[(command,)]
            flag = next(f for f in route["flags"] if f.get("long") == "--dry-run")
            self.assertTrue(flag["value_attached"])
            self.assertFalse(flag.get("value_optional"))
            self.assertTrue(route["annotations"]["requires_approval"])

    def test_line_numbers_combine_with_matching_output(self):
        for tool, option in [("grep@bsd", "-o"), ("grep@gnu", "-o"), ("rg@unknown", "--column")]:
            flags = {f[k]: f for f in load(tool)["flags"] for k in ("short", "long") if k in f}
            self.assertNotIn(option, flags["-n"]["conflicts_with"])
            self.assertNotIn("-n", flags[option]["conflicts_with"])
        self.assertIn("-N", flags["--column"]["conflicts_with"])

    def test_search_commands_refuse_program_selectors_and_gate_helpers(self):
        for name, programs, helper in [
            ("rg", {"pre", "hostname_bin"}, "search_zip"),
            ("fd", {"exec", "exec_batch"}, "list_details"),
        ]:
            doc = load(name + "@unknown")
            refused = {flag["long"][2:].replace("-", "_") for flag in doc["flags"]
                       if flag.get("risk") == "executes"}
            self.assertEqual(refused, programs)
            self.assertEqual(set(doc["annotations"]["approval_flags"]), programs | {helper})

    def test_grep_and_sed_distinguish_data_and_script_inputs(self):
        for variant in ["bsd", "gnu"]:
            grep = load("grep@" + variant)
            sed = load("sed@" + variant)
            self.assertTrue(grep["streaming_stdin_safe"])
            self.assertFalse(sed["streaming_stdin_safe"])
            self.assertTrue(sed["annotations"]["computes_paths"])
            self.assertTrue(sed["annotations"]["requires_approval"])
            self.assertNotIn("approval_flags", sed["annotations"])
            for doc in (grep, sed):
                self.assertFalse(doc["cross_flag_ordering"])
                self.assertEqual(doc["positional_args"][0]["type"], "string")
                self.assertEqual(doc["positional_args"][0]["omitted_with"], ["-e", "-f"])
                self.assertEqual(doc["positional_args"][1]["type"], "path")
            expression = next(flag for flag in sed["flags"] if flag.get("short") == "-e")
            self.assertIn("-f", expression["conflicts_with"])

    def test_conditional_operands_preserve_file_checks(self):
        for name in ("rg@unknown", "grep@bsd", "grep@gnu", "sed@bsd", "sed@gnu"):
            doc = load(name)
            self.assertEqual(doc["schema_version"], "2.0")
            pattern, paths = doc["positional_args"]
            self.assertEqual(pattern["type"], "string")
            self.assertFalse(pattern.get("required"))
            triggers = ["-e", "-f"] + (["--files"] if name.startswith("rg") else [])
            self.assertEqual(pattern["omitted_with"], triggers)
            aliases = {flag[key]: flag for flag in doc["flags"] for key in ("short", "long") if key in flag}
            self.assertLessEqual(set(triggers), aliases.keys())
            self.assertEqual(aliases["-f"]["type"], "path")
            self.assertTrue(paths["variadic"])
            self.assertEqual(paths["type"], "path")

    def test_npm_listing_can_contact_the_registry_and_write_logs(self):
        npm = routes("npm@unknown")
        for sub in ("ls", "list"):
            ann = npm[(sub,)]["annotations"]
            self.assertFalse(ann["readonly"])
            self.assertFalse(ann["idempotent"])
            self.assertTrue(ann["open_world"])
            self.assertTrue(ann["computes_paths"])
            self.assertTrue(ann["requires_approval"])
            self.assertNotIn("approval_flags", ann)
        self.assertFalse(npm[()]["annotations"]["open_world"])

    def test_ripgrep_rejects_order_dependent_type_filters(self):
        flags = {f.get("short"): f for f in load("rg@unknown")["flags"]}
        for key, peer in [("-t", "-T"), ("-T", "-t")]:
            self.assertTrue(flags[key]["repeatable"])
            self.assertIn(peer, flags[key]["conflicts_with"])

    def test_git_writes_escalate_on_both_builds(self):
        for variant in ["apple", "unknown"]:
            git = routes("git@" + variant)
            self.assertFalse(git[("status",)]["annotations"]["requires_approval"])
            for name in ("status", "diff", "branch"):
                ann = git[(name,)]["annotations"]
                self.assertFalse(ann["readonly"])
                self.assertTrue(ann["computes_paths"])
            self.assertNotIn("writes_with", git[("diff",)]["annotations"])
            self.assertTrue(git[("branch",)]["annotations"]["destructive"])
            self.assertEqual(set(git[("branch",)]["annotations"]["approval_flags"]),
                             {"branch", "delete", "D"})
            for sub in ("log", "show"):
                flag = next(f for f in git[(sub,)]["flags"] if f.get("long") == "--format")
                self.assertTrue(flag["value_attached"])
                self.assertFalse(flag.get("value_optional"))
            self.assertEqual(git[("diff",)]["annotations"]["approval_flags"], ["output"])
            self.assertIn("branch", git[("branch",)]["annotations"]["approval_flags"])
            self.assertNotIn(("reset",), git)
            for name in ["commit", "push", "restore", "add", "fetch"]:
                self.assertTrue(git[(name,)]["annotations"]["requires_approval"])

    def test_side_effects_without_flags_keep_blanket_approval(self):
        for name, path in [("gh", "pr merge"), ("docker", "rm"), ("kubectl", "apply"),
                           ("cargo", "test"), ("npm", "run"), ("npm", "ci")]:
            ann = routes(name + "@unknown")[tuple(path.split())]["annotations"]
            self.assertTrue(ann["requires_approval"])
            self.assertNotIn("approval_flags", ann)
        curl = load("curl@unknown")["annotations"]
        self.assertTrue(curl["requires_approval"])
        self.assertTrue(curl["open_world"])
        self.assertNotIn("approval_flags", curl)

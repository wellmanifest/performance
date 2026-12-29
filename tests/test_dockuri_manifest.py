"""Zero-skip conformance and live-invocation tests for src/dockuri.json."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

MANIFEST_PATH = ROOT / "src" / "dockuri.json"


def _load_strict(path: Path) -> dict[str, Any]:
    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def _load_module_from_path(rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(f"perf_manifest_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _valid_plan() -> dict[str, Any]:
    metrics = [
        {"name": "cpu", "unit": "percent", "value": 50},
        {"name": "latency", "unit": "ms", "value": 20},
    ]
    return {
        "schema": "performance.plan/v1",
        "subject": {"repository": "example/service", "revision": "a" * 40, "component": "observer"},
        "profiles": ["repository", "runtime-service"],
        "workload": {
            "id": "tail",
            "description": "latest records",
            "method": "fixed fixture",
            "warmup": "one pass",
            "samples": 3,
            "evidence": {"uri": "artifact://example/evidence/b", "sha256": "b" * 64},
        },
        "baseline": {
            "workloadId": "tail",
            "metrics": copy.deepcopy(metrics),
            "evidence": {"uri": "artifact://example/evidence/c", "sha256": "c" * 64},
        },
        "candidate": {
            "workloadId": "tail",
            "metrics": copy.deepcopy(metrics),
            "evidence": {"uri": "artifact://example/evidence/d", "sha256": "d" * 64},
        },
        "budgets": [{"metric": "cpu", "unit": "percent", "comparison": "at_most", "threshold": 60}],
        "controls": [
            {
                "kind": "repository_working_set",
                "target": "repository",
                "limit": 1000,
                "unit": "count",
                "mechanism": "narrow generated tree exclusions",
                "verification": "bounded file count",
                "exception": "",
            },
            {
                "kind": "process_resource",
                "target": "observer",
                "limit": 50,
                "unit": "percent",
                "mechanism": "runtime cpu budget",
                "verification": "cpu pressure sample",
                "exception": "",
            },
            {
                "kind": "concurrency",
                "target": "refresh",
                "limit": 1,
                "unit": "count",
                "mechanism": "coalesced refresh",
                "verification": "concurrent caller test",
                "exception": "",
            },
        ],
        "invariants": [
            {"id": kind, "kind": kind, "verification": "bounded test", "required": True}
            for kind in ("functional", "security", "resource", "authority")
        ],
        "strategy": {
            "outcome": "configuration",
            "rationale": "reduce repeated scans",
            "changedPaths": ["src/observer.py"],
            "compatibility": "same output",
        },
        "rollout": {
            "mechanism": "one local service",
            "scope": "development",
            "observationSeconds": 60,
            "abortThreshold": "latency over budget",
        },
        "rollback": {
            "mechanism": "restore prior config",
            "scope": "same service",
            "observationSeconds": 60,
            "abortThreshold": "health check fails",
        },
        "authority": {"requestOnly": True, "executionGrantEmbedded": False},
    }


class PerformanceDockuriManifestTests(unittest.TestCase):
    def test_manifest_is_closed_pure_and_non_authoritative(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["app"], "wellmanifest-performance")
        self.assertEqual(manifest["repository"], "https://github.com/wellmanifest/performance")
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)

        ops = manifest["operations"]
        self.assertEqual(len(ops), 6)
        ids = [op["id"] for op in ops]
        uris = [op["uri"] for op in ops]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(uris), len(set(uris)))

        for op in ops:
            self.assertTrue(op["uri"].startswith("proc://wellmanifest-performance/"), op["uri"])
            self.assertTrue(op["uri"].endswith("/v1"), op["uri"])
            self.assertTrue(op["effects"], op["id"])
            self.assertTrue(set(op["effects"]).issubset({"pure", "read"}), op["effects"])
            self.assertEqual(op["inputSchema"]["type"], "object")
            self.assertIs(op["inputSchema"]["additionalProperties"], False)
            self._assert_closed_schema(op["outputSchema"], op["id"])

    def _assert_closed_schema(self, schema: dict[str, Any], ctx: str) -> None:
        self.assertIsInstance(schema, dict, ctx)
        if "anyOf" in schema:
            self.assertTrue(schema["anyOf"], ctx)
            for branch in schema["anyOf"]:
                self._assert_closed_schema(branch, ctx)
            return
        stype = schema.get("type")
        if stype == "object":
            ap = schema.get("additionalProperties")
            if ap is False:
                props = schema.get("properties")
                self.assertIsInstance(props, dict, ctx)
                for key, sub in props.items():
                    self._assert_closed_schema(sub, f"{ctx}.{key}")
            else:
                self.assertIsInstance(ap, dict, ctx)
                self.assertIn("type", ap, ctx)
        elif stype == "array":
            items = schema.get("items")
            self.assertIsInstance(items, dict, ctx)
            self._assert_closed_schema(items, f"{ctx}[]")
        else:
            self.assertIn("type", schema, ctx)

    def test_runtime_refs_resolve_and_invoke_all_six_operations(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        resolved: dict[str, Any] = {}
        loaded_modules: dict[str, Any] = {}
        for op in manifest["operations"]:
            rel_path, symbol = op["runtimeRef"].split(":", 1)
            self.assertTrue(rel_path.startswith("src/"), rel_path)
            self.assertTrue((ROOT / rel_path).is_file(), rel_path)
            if rel_path not in loaded_modules:
                loaded_modules[rel_path] = _load_module_from_path(rel_path)
            fn = getattr(loaded_modules[rel_path], symbol)
            self.assertTrue(callable(fn), op["runtimeRef"])
            resolved[op["id"]] = fn

        # 1. audit_performance_repository
        repo_findings = resolved["audit_performance_repository"](ROOT)
        self.assertIsInstance(repo_findings, list)
        self.assertEqual(repo_findings, [])

        # 2 & 3. load_performance_plan + validate_performance_plan
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            good_path = tmp / "good.json"
            bad_path = tmp / "bad.json"
            inv_path = tmp / "inventory.txt"
            good_path.write_text(json.dumps(_valid_plan()), encoding="utf-8")
            bad_path.write_text(json.dumps({"schema": "performance.plan/v1"}), encoding="utf-8")
            inv_path.write_text(
                "# header\n"
                "repo-alpha\tmain\tclean\tlocal\tcheckout\n"
                "repo-ignored\tmain\tclean\tlocal\tbare\n"
                "repo-beta\tmain\tclean\tlocal\tcheckout\n",
                encoding="utf-8",
            )

            loaded_good = resolved["load_performance_plan"](good_path)
            self.assertEqual(loaded_good["schema"], "performance.plan/v1")
            self.assertEqual(resolved["validate_performance_plan"](loaded_good), [])

            loaded_bad = resolved["load_performance_plan"](bad_path)
            bad_findings = resolved["validate_performance_plan"](loaded_bad)
            self.assertTrue(bad_findings)
            for item in bad_findings:
                self.assertEqual(set(item.keys()), {"code", "path", "message"})
                self.assertIsInstance(item["code"], str)
                self.assertIsInstance(item["path"], str)
                self.assertIsInstance(item["message"], str)

            # 4. parse_performance_inventory
            parsed_inv = resolved["parse_performance_inventory"](inv_path)
            self.assertEqual(parsed_inv, ["repo-alpha", "repo-beta"])

        # 5. audit_performance_python_ast
        py_clean: list[dict[str, Any]] = []
        resolved["audit_performance_python_ast"]("sample.py", "def ok():\n    return 1\n", py_clean)
        self.assertEqual(py_clean, [])

        py_bad: list[dict[str, Any]] = []
        resolved["audit_performance_python_ast"](
            "slow.py",
            "import subprocess\nfor p in ['a', 'b']:\n    subprocess.run(['echo', p], check=False)\n",
            py_bad,
        )
        self.assertIn("PERF-AUDIT-SUBPROC-001", {item["code"] for item in py_bad})
        for item in py_bad:
            self.assertEqual(set(item.keys()), {"code", "path", "line", "message"})
            self.assertIsInstance(item["line"], int)

        # 6. audit_performance_rust_source
        rs_clean: list[dict[str, Any]] = []
        resolved["audit_performance_rust_source"](
            "sample.rs",
            ["fn ok() -> i32 { 1 }"],
            rs_clean,
        )
        self.assertEqual(rs_clean, [])


if __name__ == "__main__":
    unittest.main()

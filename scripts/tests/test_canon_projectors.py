# SPDX-License-Identifier: Apache-2.0
"""The workflow schema's draw model pattern is projected from one registry row."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("canon_projectors",
                                              ROOT / "scripts/canon-projectors.py")
projectors = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projectors)


def registry_providers() -> list[str]:
    rows = yaml.safe_load((ROOT / "canon/builtins.yaml").read_text())["builtins"]
    return next(r for r in rows if r["id"] == "nika:image_generate")["model_providers"]


def schema_pattern(path: Path) -> str:
    node = json.loads(path.read_text())
    for key in projectors.DRAW_MODEL_PATH:
        node = node[key]
    return node


class DrawModelPatternTests(unittest.TestCase):
    def test_the_schema_holds_the_registry_list_and_nothing_else(self):
        pattern = schema_pattern(ROOT / "schemas/workflow.schema.json")
        self.assertEqual(pattern, projectors.draw_model_pattern())
        self.assertEqual(re.match(r"\^\(([^)]*)\)", pattern).group(1).split("|"),
                         registry_providers())
        for provider in registry_providers():
            self.assertTrue(re.fullmatch(pattern, f"{provider}/some-model-1"))
        for model in ["acme/painter-1", "openai/", "openai/gpt image",
                      "openai/${{inputs.m}}", "gpt-image-2", "OPENAI/gpt-image-2"]:
            with self.subTest(model=model):
                self.assertIsNone(re.fullmatch(pattern, model))

    def test_check_reports_a_hand_edited_pattern_and_write_restores_it(self):
        source = (ROOT / "schemas/workflow.schema.json").read_text()
        good = schema_pattern(ROOT / "schemas/workflow.schema.json")
        edited = source.replace(json.dumps(good), json.dumps("^(openai|acme)/[^\\s$]+$"))
        self.assertNotEqual(edited, source)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "workflow.schema.json"
            path.write_text(edited)
            err = io.StringIO()
            with patch.object(projectors, "SCHEMA_PATH", path), contextlib.redirect_stderr(err):
                self.assertTrue(projectors.project_schema(write=False))
                self.assertEqual(path.read_text(), edited)
            self.assertIn("DRIFT", err.getvalue())
            out = io.StringIO()
            with patch.object(projectors, "SCHEMA_PATH", path), contextlib.redirect_stdout(out):
                self.assertTrue(projectors.project_schema(write=True))
                self.assertFalse(projectors.project_schema(write=False))
            self.assertEqual(path.read_text(), source)

    def test_a_row_without_the_list_refuses_to_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "builtins.yaml"
            rows = yaml.safe_load((ROOT / "canon/builtins.yaml").read_text())
            for row in rows["builtins"]:
                row.pop("model_providers", None)
            path.write_text(yaml.safe_dump(rows))
            with patch.object(projectors, "BUILTINS_PATH", path), \
                    contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as stop:
                projectors.draw_model_pattern()
            self.assertEqual(stop.exception.code, 2)


if __name__ == "__main__":
    unittest.main()

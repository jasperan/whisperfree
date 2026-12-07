"""Architecture and registry invariants (no hardware, model or network).

These replace prose that used to live in docs/DEVELOPMENT.md: the UI/worker
boundary, the model registry being the single source of model ids, the command
tables staying in sync, and the CI/packaging wiring.
"""

import ast
import re
from pathlib import Path

from whisperfree.actions import _COMMAND_KEYS
from whisperfree.cli import build_parser
from whisperfree.config import DEFAULT_MODEL, MODEL_IDS, MODELS, Config
from whisperfree.postprocess import _COMMAND_ALIASES, COMMAND_LABELS

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "whisperfree"

# The UI thread must never touch audio, the model, or keyboard simulation.
_UI_FORBIDDEN = {
    "whisperfree.audio", "whisperfree.transcriber", "whisperfree.actions", "whisperfree.app",
    "sounddevice", "faster_whisper", "onnx_asr", "onnxruntime", "ctranslate2", "pynput",
}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = ("whisperfree" + ("." + node.module if node.module else "")) if node.level else node.module
            mods.add(base)
            if node.level and not node.module:  # "from . import x"
                mods.update(f"whisperfree.{a.name}" for a in node.names)
    return mods


def test_ui_does_not_import_audio_or_model_layers():
    bad = _imported_modules(PKG / "ui.py") & _UI_FORBIDDEN
    assert not bad, f"ui.py must stay on the UI side of the thread boundary, found {sorted(bad)}"


def test_ui_and_cli_take_model_ids_from_registry():
    for name in ("ui.py", "cli.py"):
        tree = ast.parse((PKG / name).read_text(encoding="utf-8"))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        literals = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        assert "MODEL_IDS" in names, f"{name} must derive model choices from config.MODEL_IDS"
        assert not literals & set(MODEL_IDS), f"{name} hardcodes model ids: {sorted(literals & set(MODEL_IDS))}"


def test_cli_model_choices_match_registry():
    action = next(a for a in build_parser()._actions if "--model" in a.option_strings)
    assert list(action.choices) == list(MODELS)


def test_registry_entries_are_loadable_by_an_engine():
    assert DEFAULT_MODEL in MODELS
    assert MODEL_IDS == list(MODELS)
    for spec in MODELS.values():
        assert spec.engine in {"whisper", "parakeet"}, spec
        assert spec.languages is None or (isinstance(spec.languages, frozenset) and spec.languages), spec
        assert spec.download_mb > 0 and spec.summary and spec.repo
        if spec.engine == "whisper":
            assert spec.repo == spec.id  # faster-whisper resolves the size name itself


def test_every_registered_model_survives_sanitize():
    for model_id in MODELS:
        cfg = Config(model_size=model_id)
        cfg.sanitize()
        assert cfg.model_size == model_id


def test_command_tables_stay_in_sync():
    spoken = {name for name, aliases in _COMMAND_ALIASES.items() if aliases}
    assert spoken <= set(_COMMAND_KEYS), f"spoken commands with no keystroke: {sorted(spoken - set(_COMMAND_KEYS))}"
    assert spoken <= set(COMMAND_LABELS), f"spoken commands with no UI label: {sorted(spoken - set(COMMAND_LABELS))}"
    assert set(COMMAND_LABELS) <= set(_COMMAND_KEYS)


def test_release_workflow_runs_tests_and_can_publish():
    wf = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
    assert re.search(r"^\s*contents:\s*write\b", wf, re.M), "tagged builds need contents: write to attach the exe"
    assert "pytest tests" in wf


def test_build_artifacts_stay_out_of_git():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").split()
    assert {"dist/", "artifacts/"} <= set(ignored)


def test_packaging_bundles_the_theme_directory():
    assert (PKG / "assets" / "theme.json").is_file()
    spec = (ROOT / "whisperfree.spec").read_text(encoding="utf-8")
    assert '"whisperfree", "assets"' in spec and '"whisperfree/assets"' in spec


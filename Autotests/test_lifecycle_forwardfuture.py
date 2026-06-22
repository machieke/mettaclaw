import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from lifecycle.cli import main as lifecycle_cli_main
from lifecycle.forwardfuture import (
    convert_catalog,
    convert_loop,
    validate_lifecycles,
    write_import,
)


def sample_loop():
    return {
        "number": "001",
        "slug": "overnight-docs-sweep",
        "title": "The docs sweep",
        "url": "https://signals.forwardfuture.ai/loop-library/loops/overnight-docs-sweep/",
        "category": {"slug": "engineering", "label": "Engineering"},
        "author": "Matthew Berman",
        "published": "2026-06-12",
        "modified": "2026-06-18",
        "description": "Compare documentation with the current codebase, fix drift, and open a pull request.",
        "useWhen": "Use whenever implementation changes may have left docs behind.",
        "prompt": "Review the codebase, update stale documentation, verify the changes, then open a pull request.",
        "verification": {
            "title": "Documentation matches the current implementation.",
            "detail": "Finish with a reviewable pull request and passing checks.",
        },
        "steps": [
            "Review implementation changes since the last documentation pass.",
            "Compare documentation with the code, configuration, commands, and behavior that now ship.",
            "Update only stale material, then verify commands, links, and examples.",
            "Run the relevant checks and open a pull request.",
        ],
        "why": "The loop ties documentation to implementation.",
        "implementationNote": "Keep the scope tied to real implementation changes. Do not rewrite accurate documentation just to create activity.",
        "keywords": ["AI coding agent", "documentation audit", "pull request workflow"],
        "related": [
            {
                "slug": "production-error-sweep",
                "title": "The production error sweep",
                "url": "https://signals.forwardfuture.ai/loop-library/loops/production-error-sweep/",
            }
        ],
    }


def sample_catalog():
    return {
        "schemaVersion": 2,
        "name": "Loop Library",
        "publisher": "Forward Future",
        "updated": "2026-06-21",
        "loopCount": 1,
        "url": "https://signals.forwardfuture.ai/loop-library/",
        "catalogUrl": "https://signals.forwardfuture.ai/loop-library/catalog.json",
        "loops": [sample_loop()],
    }


def test_convert_loop_maps_source_to_lifecycle_definition():
    lifecycle = convert_loop(sample_loop())

    assert lifecycle["id"] == "forwardfuture.overnight-docs-sweep"
    assert lifecycle["domain"] == "Engineering"
    assert lifecycle["source"]["published"] == "2026-06-12"
    assert lifecycle["success_criteria"][0]["evaluator"] == "hybrid"
    assert "pull request URL or patch summary" in lifecycle["success_criteria"][0]["evidence_required"]
    assert "approval_required" in {state["id"] for state in lifecycle["states"]}
    assert any(transition["to"] == "approval_required" for transition in lifecycle["transitions"])
    assert lifecycle["related_lifecycles"][0]["id"] == "forwardfuture.production-error-sweep"
    assert lifecycle["source_prompt"].startswith("Review the codebase")


def test_catalog_conversion_validates_and_writes_yaml(tmp_path):
    lifecycles, index = convert_catalog(sample_catalog(), imported_at="2026-06-22T00:00:00Z")
    passed, errors = validate_lifecycles(lifecycles)

    assert passed == 1
    assert errors == []

    write_import(lifecycles, index, tmp_path)
    lifecycle_path = tmp_path / "overnight-docs-sweep.lifecycle.yaml"
    index_path = tmp_path / "index.yaml"

    assert lifecycle_path.exists()
    assert index_path.exists()

    loaded = yaml.safe_load(lifecycle_path.read_text(encoding="utf-8"))
    loaded_index = yaml.safe_load(index_path.read_text(encoding="utf-8"))

    assert loaded["schema_version"] == "omegaclaw.lifecycle.v0.1"
    assert loaded["constraints"]["iteration_cap"] == 8
    assert loaded_index["count"] == 1
    assert loaded_index["lifecycles"][0]["file"] == "overnight-docs-sweep.lifecycle.yaml"


def test_cli_dry_run_validates_without_writing(tmp_path, capsys):
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(json.dumps(sample_catalog()), encoding="utf-8")
    out_dir = tmp_path / "out"

    result = lifecycle_cli_main(
        [
            "import-loop-library",
            "--catalog",
            str(catalog_path),
            "--out",
            str(out_dir),
            "--dry-run",
            "--validate",
        ]
    )

    captured = capsys.readouterr()
    assert result == 0
    assert "Fetched catalog: Loop Library schemaVersion=2 loopCount=1 updated=2026-06-21" in captured.out
    assert "Converted: 1 lifecycle definitions" in captured.out
    assert "Validated: 1 passed, 0 failed" in captured.out
    assert "No actions executed: dry-run mode" in captured.out
    assert not out_dir.exists()


"""Pruebas de la interfaz de terminal de experimentation (I4 V0.4)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

from analysis import load_results
from experimentation import get_default_config, save_config, set_resolution, update_config
from experimentation.__main__ import main

ROOT = Path(__file__).resolve().parents[1]


def _short_config_file(tmp_path: Path, name: str = "short_config.json", *, rect: bool = False) -> Path:
    if rect:
        config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
        config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
        config["run_id"] = "cli_real_short"
        config["simulation"]["max_time"] = 0.002
        config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
        config["evaluation"]["metric_interval_steps"] = 1
        config["evaluation"]["snapshot_interval_steps"] = 1
    else:
        config = copy.deepcopy(get_default_config("pilot"))
        config["simulation"]["max_time"] = 0.01
        config["evaluation"]["metric_interval_steps"] = 1
        config["evaluation"]["snapshot_interval_steps"] = 5
    return save_config(config, tmp_path / name)


def test_cli_module_help_runs(root):
    completed = subprocess.run(
        [sys.executable, "-m", "experimentation", "--help"],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert "--official" in completed.stdout
    assert "--check-only" in completed.stdout


def test_cli_check_only_official_plan_writes_reports_and_returns_ready(tmp_path, capsys):
    report_dir = tmp_path / "readiness"
    code = main(
        [
            "--plan",
            str(ROOT / "configs" / "experiment_plan.json"),
            "--check-only",
            "--report-dir",
            str(report_dir),
        ]
    )
    assert code == 0
    json_path = report_dir / "readiness_report.json"
    md_path = report_dir / "readiness_report.md"
    assert json_path.is_file() and md_path.is_file()
    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert report["decision"] == "READY"
    assert report["blocking_checks"] == []
    assert all(
        check["status"] == "PASS"
        for check in report["checks"]
        if check["id"].startswith("dep.i2.")
    )
    output = capsys.readouterr().out
    assert "Preflight: READY" in output
    assert "Informe JSON" in output
    assert "readiness_report.json" in output


def test_cli_official_blocks_invalid_plan_and_rejects_mocks(tmp_path, capsys):
    invalid_plan = tmp_path / "invalid_plan.json"
    invalid_plan.write_text(json.dumps({"base": {}, "design": {}}), encoding="utf-8")
    out_official = tmp_path / "official_out"
    report_dir = tmp_path / "reports"
    code = main(
        [
            "--plan",
            str(invalid_plan),
            "--output",
            str(out_official),
            "--official",
            "--report-dir",
            str(report_dir),
        ]
    )
    assert code == 1
    assert not out_official.exists()
    report = json.loads((report_dir / "readiness_report.json").read_text(encoding="utf-8"))
    assert report["decision"] == "NOT_READY"
    captured = capsys.readouterr()
    assert "NOT_READY" in captured.err

    config_path = _short_config_file(tmp_path, "short.json")
    out_rejected = tmp_path / "rejected"
    code = main(
        [
            "--config",
            str(config_path),
            "--output",
            str(out_rejected),
            "--official",
            "--mocks",
        ]
    )
    assert code == 2
    assert not out_rejected.exists()
    assert "no combine" in capsys.readouterr().err.lower()


def test_cli_development_mocks_export_provisional_individual_and_plan_config(tmp_path, capsys):
    config_path = _short_config_file(tmp_path, "short_mock.json")

    out_config = tmp_path / "dev_mock_config"
    code = main(
        [
            "--config",
            str(config_path),
            "--output",
            str(out_config),
            "--mocks",
            "--quiet",
        ]
    )
    assert code == 0
    loaded = load_results(out_config)
    assert loaded["summary"].shape[0] == 1
    metadata = loaded["metadata"]
    assert metadata["origin"] == "synthetic"
    assert metadata["uses_provisional"] is True
    assert metadata["dependencies"]["origins"] == {
        "simulation": "provisional",
        "metrics": "provisional",
        "validation": "provisional",
    }
    assert "provisional" in metadata["notes"].lower()
    captured = capsys.readouterr()
    assert "provisional" in captured.err.lower()

    # En este repositorio configs/pilot.json es una configuracion individual;
    # el CLI tambien la acepta mediante --plan y la ejecuta como una sola simulacion.
    out_plan = tmp_path / "dev_mock_plan_single"
    code = main(
        [
            "--plan",
            str(config_path),
            "--output",
            str(out_plan),
            "--mocks",
            "--quiet",
        ]
    )
    assert code == 0
    loaded_plan = load_results(out_plan)
    assert loaded_plan["summary"].shape[0] == 1
    assert loaded_plan["metadata"]["origin"] == "synthetic"


def test_cli_development_real_single_config_exports_with_provenance(tmp_path, capsys):
    config_path = _short_config_file(tmp_path, "short_real.json", rect=True)
    output_dir = tmp_path / "dev_real"
    code = main(
        ["--config", str(config_path), "--output", str(output_dir), "--quiet"]
    )
    assert code == 0
    loaded = load_results(output_dir)
    assert loaded["summary"].shape[0] == 1
    assert loaded["summary"].iloc[0]["status"] == "completed"
    metadata = loaded["metadata"]
    assert metadata["origin"] == "experimental"
    assert metadata["uses_provisional"] is False
    assert metadata["all_real"] is True
    assert metadata["dependencies"]["origins"] == {
        "simulation": "real",
        "metrics": "real",
        "validation": "real",
    }
    assert metadata["development_mode"] is True
    assert metadata["official"] is False


def test_cli_check_only_with_mocks_marks_provisional_and_not_ready(tmp_path, capsys):
    config_path = _short_config_file(tmp_path, "short_check.json")
    report_dir = tmp_path / "mock_readiness"
    code = main(
        [
            "--config",
            str(config_path),
            "--check-only",
            "--mocks",
            "--report-dir",
            str(report_dir),
        ]
    )
    assert code == 1
    report = json.loads((report_dir / "readiness_report.json").read_text(encoding="utf-8"))
    assert report["decision"] == "NOT_READY"
    assert report["dependencies"]["uses_provisional"] is True
    by_id = {check["id"]: check for check in report["checks"]}
    assert by_id["dep.no_mocks"]["status"] == "FAIL"
    assert "dep.no_mocks" in report["blocking_checks"]

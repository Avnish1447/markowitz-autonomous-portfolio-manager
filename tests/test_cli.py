"""CLI entrypoint tests covering TC-17 (clean run, breach exit code, --days validation)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from src.cli import main
from src.simulation.engine import SimulationEngine


def test_cli_clean_run_returns_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    market_csv = tmp_path / "market.csv"
    clients_json = tmp_path / "clients.json"
    out_dir = tmp_path / "out"

    rc = main(
        [
            "--market-data",
            str(market_csv),
            "--clients",
            str(clients_json),
            "--output",
            str(out_dir),
            "--days",
            "5",
        ]
    )

    captured = capsys.readouterr()
    assert rc == 0
    assert market_csv.exists()
    assert clients_json.exists()
    assert (out_dir / "summary.json").exists()
    assert "Interactive dashboard written to:" in captured.out


def test_cli_returns_one_on_compliance_breach(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    market_csv = tmp_path / "market.csv"
    clients_json = tmp_path / "clients.json"
    out_dir = tmp_path / "out"

    original_run = SimulationEngine.run

    def run_with_breach(self: SimulationEngine) -> dict:
        summary = original_run(self)
        summary["executed_compliance_breaches"] = 1
        return summary

    monkeypatch.setattr(SimulationEngine, "run", run_with_breach)

    rc = main(
        [
            "--market-data",
            str(market_csv),
            "--clients",
            str(clients_json),
            "--output",
            str(out_dir),
            "--days",
            "5",
        ]
    )

    captured = capsys.readouterr()
    assert rc == 1
    assert "Compliance breach invariant violated" in captured.err


@pytest.mark.parametrize("bad_days", ["0", "-1"])
def test_cli_rejects_non_positive_days(
    bad_days: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    market_csv = tmp_path / "market.csv"
    clients_json = tmp_path / "clients.json"
    out_dir = tmp_path / "out"

    rc = main(
        [
            "--market-data",
            str(market_csv),
            "--clients",
            str(clients_json),
            "--output",
            str(out_dir),
            "--days",
            bad_days,
        ]
    )

    captured = capsys.readouterr()
    assert rc != 0
    assert "--days must be >= 1" in captured.err
    assert not market_csv.exists()


def test_cli_subprocess_days_zero_exits_nonzero(tmp_path: Path) -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.cli",
            "--market-data",
            str(tmp_path / "market.csv"),
            "--clients",
            str(tmp_path / "clients.json"),
            "--output",
            str(tmp_path / "out"),
            "--days",
            "0",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode != 0
    assert "--days must be >= 1" in proc.stderr

from __future__ import annotations

import json
from pathlib import Path

import pytest

from icp import cli, experiments, report

ROOT = Path(__file__).resolve().parents[1]


def test_rules_validate(tmp_path: Path, capsys) -> None:
    assert cli.main(["rules", "validate"]) == 0 and "16 rules" in capsys.readouterr().out
    bad = tmp_path / "bad.toml"
    bad.write_text(
        '[[rule]]\nid = "X-1"\ntype = "restricted_list"\nsource = "short"\neffective_from = 2026-01-01\n',
        encoding="utf-8",
    )
    assert cli.main(["rules", "validate", str(bad)]) == 1
    assert cli.main(["rules", "validate", str(tmp_path / "missing.toml")]) == 1


def test_bench_rejects_unknown_names() -> None:
    with pytest.raises(SystemExit):
        cli.main(["bench", "nope"])


def test_demo_runs(capsys) -> None:
    assert cli.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "SYNTHETIC DATA ONLY" in out and "Held for compliance review" in out and "summary checks pass: True" in out
    assert "first found by C7" in out and "no control covers short-position-reporting" in out
    assert "15/15 planted breaches caught" in out and "(no reasons shown)" in out
    assert "7. Strategy" in out and "of weight draws" in out and "engineers" in out


def test_demo_survives_a_closed_pipe(monkeypatch) -> None:
    def closed() -> None:
        raise BrokenPipeError

    monkeypatch.setattr(cli, "demo", closed)
    monkeypatch.setattr(cli.os, "dup2", lambda fd, fd2: None)
    assert cli.main(["demo"]) == 0


def test_serve_starts_the_api(monkeypatch) -> None:
    import uvicorn

    started = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port: started.update(host=host, port=port))
    assert cli.main(["serve", "--port", "8123"]) == 0 and started == {"host": "127.0.0.1", "port": 8123}


def test_committed_reports_are_reproducible() -> None:
    """Every number in reports/ (latency and environment aside) comes out the same from a fresh run."""
    assert experiments.bench(out=ROOT / "reports", check=True) == []


def test_bench_writes_and_checks(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(experiments, "BENCHES", {"disclosure": experiments.disclosure})
    assert experiments.bench(out=tmp_path, check=True) == [f"{tmp_path / 'disclosure.json'} is missing"]
    assert experiments.bench(out=tmp_path) == []
    data = json.loads((tmp_path / "disclosure.json").read_text(encoding="utf-8"))
    data["obligations"]["total"] = -1
    (tmp_path / "disclosure.json").write_text(json.dumps(data), encoding="utf-8")
    assert experiments.bench(out=tmp_path, check=True) == [f"{tmp_path / 'disclosure.json'} differs from a fresh run"]


def test_readme_tables_match_the_reports(monkeypatch, capsys) -> None:
    assert report.update(ROOT, check=True) == []
    monkeypatch.chdir(ROOT)
    assert cli.main(["report", "--check"]) == 0


def test_report_rewrites_stale_blocks(tmp_path: Path, capsys) -> None:
    (tmp_path / "reports").mkdir()
    for name in report.NAMES:
        (tmp_path / "reports" / f"{name}.json").write_text(
            (ROOT / "reports" / f"{name}.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
    readme = tmp_path / "README.md"
    blocks = "".join(f"<!-- BEGIN {name} -->\nstale\n<!-- END {name} -->\n\n" for name in report.RENDERERS)
    readme.write_text(blocks, encoding="utf-8")
    assert report.update(tmp_path, check=True) == ["README.md"]
    assert report.update(tmp_path) == ["README.md"] and "stale" not in readme.read_text(encoding="utf-8")
    assert report.update(tmp_path, check=True) == []
    readme.write_text("<!-- BEGIN nope -->\nx\n<!-- END nope -->\n", encoding="utf-8")
    with pytest.raises(KeyError):
        report.update(tmp_path)
    assert report.table(["a"], [["x|y"]]).endswith("| x\\|y |")

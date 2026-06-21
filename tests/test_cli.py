"""M6: CLI end-to-end (isolated store) and friendly errors."""

from __future__ import annotations

from typer.testing import CliRunner

from civicgraph.cli.main import app

runner = CliRunner()


def test_unknown_slice_exits_cleanly(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CIVICGRAPH_DATA_DIR", str(tmp_path))
    res = runner.invoke(app, ["ingest", "--slice", "does-not-exist"])
    assert res.exit_code == 1
    assert "available" in res.output


def test_full_pipeline_cli(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CIVICGRAPH_DATA_DIR", str(tmp_path))

    assert runner.invoke(app, ["ingest"]).exit_code == 0
    assert runner.invoke(app, ["build"]).exit_code == 0
    assert runner.invoke(app, ["resolve"]).exit_code == 0

    found = runner.invoke(app, ["search", "Redbud"])
    assert found.exit_code == 0
    assert "Redbud" in found.output

    resolved = runner.invoke(
        app, ["resolve-name", "Margaret Whitfield", "--state", "OK", "--kind", "person"]
    )
    assert resolved.exit_code == 0
    assert "confidence" in resolved.output


def test_eval_cli(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CIVICGRAPH_DATA_DIR", str(tmp_path))
    res = runner.invoke(app, ["eval"])
    assert res.exit_code == 0
    assert '"f1": 1.0' in res.output

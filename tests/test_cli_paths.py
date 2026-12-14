"""The CLI and report find data/, trace/ and the git commit from the project root, not the working directory.

Notional system · self-directed practice.
"""
import os

from src import cli, report

from conftest import ROOT


def test_cli_root_is_the_project_root():
    assert os.path.samefile(cli.ROOT, ROOT) and os.path.samefile(report.ROOT, ROOT)
    assert os.path.isdir(os.path.join(cli.ROOT, "config")) and os.path.isdir(os.path.join(cli.ROOT, "trace"))


def test_git_commit_does_not_depend_on_the_working_directory(tmp_path, monkeypatch):
    at_root = report._git_commit()
    monkeypatch.chdir(tmp_path)
    assert report._git_commit() == at_root


def test_cli_defaults_point_at_the_project_root(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(cli, "cmd_passes", lambda c, o: seen.update(config=c, out=o))
    monkeypatch.chdir(tmp_path)
    cli.main(["passes"])
    assert seen == {"config": os.path.join(ROOT, "config"), "out": os.path.join(ROOT, "out")}

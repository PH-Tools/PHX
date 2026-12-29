"""CI enforces the limits that the settings state."""

import re

from tests.test_repo_rules._source import REPO


def test_ci_enforces_the_coverage_floor():
    settings = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    workflow = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert re.search(r"^fail_under = [1-9]", settings, re.M)
    assert re.search(r"^ +- run: python -m pytest tests/ [^#\n]*--cov=PHX\b", workflow, re.M), (
        "pytest applies 'fail_under' in pyproject.toml only when it measures coverage: run the 'Tests' job in "
        "ci.yml with --cov=PHX."
    )

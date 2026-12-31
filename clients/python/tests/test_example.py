"""The example runs offline and shows the allowed and the refused paths."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

EXAMPLE = Path(__file__).parent.parent / "examples" / "budget_guard.py"


def run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(EXAMPLE), *arguments],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_example_runs_offline_over_both_manifests() -> None:
    completed = run()
    assert completed.returncode == 0, completed.stderr
    output = completed.stdout

    assert "manifest  no-default.json" in output
    assert "manifest  weather.json" in output
    assert "mcp_pay 0.1" in output

    # The manifest with no default prices only the tools it lists.
    no_default = output.split("manifest  weather.json")[0]
    # The priced tool is allowed at the price in the manifest, and is called.
    assert "get_forecast     per_call   0.003 USD     allowed" in no_default
    assert "called: answer from get_forecast" in no_default
    # A tool the manifest prices as tiered has no per-call amount to compare.
    assert "tiered pricing has no fixed per-call amount" in no_default
    # A tool no rule covers, in a manifest with no default, is refused.
    assert "the manifest does not price 'get_stock_price'" in no_default
    # Refused tools are never called.
    assert "called: answer from get_stock_price" not in no_default
    assert "refused, tool not called" in no_default


def test_example_over_the_spec_manifest_only() -> None:
    completed = run(str(EXAMPLE.parent / "manifests" / "weather.json"))
    assert completed.returncode == 0, completed.stderr
    # The spec example has a free default, so an unlisted tool is free, not unknown.
    assert "get_stock_price  free       0             allowed" in completed.stdout

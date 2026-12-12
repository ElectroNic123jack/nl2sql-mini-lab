import subprocess
import sys
from pathlib import Path


def test_counterexample_runs_without_a_key_or_an_existing_database(tmp_path):
    script = Path(__file__).resolve().parents[1] / "examples" / "counterexample.py"
    result = subprocess.run(
        [sys.executable, str(script)], cwd=tmp_path, capture_output=True,
        text=True, encoding="utf-8", timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "dataset,joined_rows,unique_orders,paid_orders,match",
        "original,6,5,5,False",
        "merged_lines,5,5,5,True",
    ]
    assert not list(tmp_path.iterdir())

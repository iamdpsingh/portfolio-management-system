import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from demo_support import prepare


def main():
    with tempfile.TemporaryDirectory(prefix="portfolio-smoke-") as directory:
        root = Path(directory)
        request = prepare(root)

        def call(value, expected=0):
            path = root / "request.json"
            path.write_text(json.dumps(value))
            result = subprocess.run(  # noqa: S603 — fixed installed CLI, no shell
                [
                    str(Path(sys.executable).parent / "portfolio-management-system"),
                    "run",
                    "--file",
                    str(path),
                ],
                env=os.environ.copy(),
                capture_output=True,
                text=True,
                timeout=30,
            )  # noqa: S603 — fixed installed CLI, synthetic temporary input, no shell
            assert result.returncode == expected, result.stderr
            return json.loads(result.stdout)["result"] if expected == 0 else result.stderr

        result = call(request)
        assert result["result"]["balance"] == "1000"
        fill = {
            "id": "fill",
            "action": "fill",
            "fill": {
                "execution_id": "e1",
                "symbol": "SYN",
                "currency": "USD",
                "side": "buy",
                "quantity": "5",
                "price": "100",
                "fee": "1",
                "timestamp": "2026-01-01T00:00:00Z",
            },
        }
        call(fill)
        assert call(fill)["duplicate"]
        state = call({"action": "snapshot"})["state"]
        assert state["cash"]["USD"] == "499" and state["positions"]["SYN"]["quantity"] == "5"
        error = call({"private_secret": "must-not-leak"}, 2)
        assert "must-not-leak" not in error
    print(
        "PASS: component 51 actual CLI, independent expected values, deterministic restart/retry or stateless reproduction and redacted invalid input"
    )


if __name__ == "__main__":
    main()

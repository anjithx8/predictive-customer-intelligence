"""Run with python -m phase1.run from the project root."""
import os
from datetime import datetime, timezone
os.environ["OPENBLAS_NUM_THREADS"] = "3"

from .data import ROOT, load
from .audit import audit
from .train import fit
from .evaluate import evaluate


def main():
    run = ROOT / "artifacts/phase1" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run.mkdir(parents=True)
    print("Run directory", run, flush=True)
    (run / "models").mkdir()
    df = load()
    audit(df, run)
    fit(df, run / "models")
    evaluate(df, run)


if __name__ == "__main__":
    main()

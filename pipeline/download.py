"""Download the two public datasets into data/raw. Files already there are kept."""

from __future__ import annotations

import shutil
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

SOURCES = {
    # Flattened copy of bigquery-public-data.ga4_obfuscated_sample_ecommerce (1.8 GB).
    # The revision is pinned so everyone builds from the same file.
    "store_events.csv": (
        "https://huggingface.co/datasets/gizdevans/ga4-bq-flattened-data/resolve/"
        "29f8ceef9152ff23b9c5446f40c1fb7c059f34d5/full_flatten_data.csv"
    ),
    # Kevin Hillstrom's email experiment (4 MB). The host only serves plain http.
    "email_experiment.csv": (
        "http://www.minethatdata.com/"
        "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
    ),
}


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        target = RAW / name
        if target.exists():
            print(f"{name}: already downloaded")
            continue
        print(f"{name}: downloading ...")
        partial = target.with_suffix(".partial")
        with urllib.request.urlopen(url) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out, length=1 << 20)
        partial.rename(target)
        print(f"{name}: {target.stat().st_size / 1e6:,.0f} MB")


if __name__ == "__main__":
    main()

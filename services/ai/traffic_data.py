"""Verified public input for the US I-94 traffic-volume experiments."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pandas as pd

TRAFFIC_DATA_PATH = Path(__file__).resolve().parent / "data/traffic/Metro_Interstate_Traffic_Volume.csv"
TRAFFIC_DATA_PROVENANCE = {
    "source": "https://doi.org/10.24432/C5X60B",
    "license": "CC BY 4.0",
    "geography": "I-94 westbound, Minneapolis–Saint Paul, Minnesota, US",
    "label": "hourly vehicle count, Minnesota DOT ATR station 301",
    "sha256_lf": "0411ba6c43127a29cefa4d8f39708b9d77979d9dcf895f2d212506fe947b673c",
}


def read_public_traffic_data(path: Path = TRAFFIC_DATA_PATH) -> pd.DataFrame:
    # The UCI archive uses CRLF and the repository copy uses LF.
    contents = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(contents).hexdigest() != TRAFFIC_DATA_PROVENANCE["sha256_lf"]:
        raise ValueError("Traffic input differs from the verified UCI I-94 release")
    return pd.read_csv(BytesIO(contents))


def chronological_split(timestamps: pd.Series) -> int:
    """Keep every row at the 80% boundary hour in the holdout."""
    boundary = timestamps.iloc[int(0.8 * len(timestamps))]
    return int(timestamps.searchsorted(boundary))

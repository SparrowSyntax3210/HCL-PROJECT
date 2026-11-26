"""Clean and combine the Spotify stream, audio-feature, and genre CSVs.

Run from the project root:
    python python/clean_and_merge.py

The script downloads missing public source CSVs into data/raw/, leaves raw files
untouched, and writes one unioned, track-level CSV plus a quality report.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

SOURCES = {
    "spotify2023": {
        "file": RAW / "spotify-2023.csv",
        "url": "https://raw.githubusercontent.com/ditzaa/spotify-2023-data-insights/main/spotify-2023.csv",
    },
    "genres": {
        "file": RAW / "spotify_tracks_genres.csv",
        "url": "https://huggingface.co/datasets/deekshirao/spotify-tracks-dataset/resolve/main/dataset.csv",
    },
    "spotify2024": {
        "file": RAW / "Most Streamed Spotify Songs 2024.csv",
        "url": None,  # This file was already supplied in the project folder.
    },
}


def download_if_missing(name: str, config: dict, allow_download: bool) -> Path:
    path = config["file"]
    if path.exists():
        return path
    if not allow_download or not config["url"]:
        raise FileNotFoundError(f"Missing {name} data: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {name} dataset...")
    try:
        request = urllib.request.Request(
            config["url"], headers={"User-Agent": "music-streaming-analysis/1.0"}
        )
        with urllib.request.urlopen(request, timeout=90) as response, path.open("wb") as out:
            out.write(response.read())
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Could not download {name} from {config['url']}: {exc}. "
            f"Download it in a browser and save it as {path.name} in {RAW}."
        ) from exc
    return path


def read_csv(path: Path) -> pd.DataFrame:
    errors = []
    for encoding in ("utf-8-sig", "cp1252", "latin1"):
        try:
            return pd.read_csv(path, encoding=encoding, low_memory=False)
        except UnicodeDecodeError as exc:
            errors.append(f"{encoding}: {exc}")
    raise ValueError(f"Unable to decode {path}. " + " | ".join(errors))


def norm_col(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def norm_text(value: object) -> str:
    if pd.isna(value):
        return ""
    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def artist_primary(value: object) -> str:
    if pd.isna(value):
        return ""
    raw = str(value).strip()
    # Several Spotify track exports store credited artists as a Python/JSON list.
    if raw.startswith("["):
        try:
            parsed = json.loads(raw.replace("'", '"'))
            if isinstance(parsed, list) and parsed:
                raw = str(parsed[0])
        except (json.JSONDecodeError, TypeError):
            try:
                import ast
                parsed = ast.literal_eval(raw)
                if isinstance(parsed, list) and parsed:
                    raw = str(parsed[0])
            except (ValueError, SyntaxError):
                pass
    # The 2023 chart export joins credited artists with commas.
    return raw.split(",", 1)[0].strip()


ALIASES = {
    "track": {"track", "trackname", "name"},
    "artist": {"artist", "artists", "artistsname", "artistname"},
}


def prepare_source(name: str, path: Path) -> tuple[pd.DataFrame, dict]:
    raw = read_csv(path)
    original_rows = len(raw)
    rename_map = {col: norm_col(col) for col in raw.columns}
    frame = raw.rename(columns=rename_map).copy()
    track_col = next((c for c in frame.columns if c in ALIASES["track"]), None)
    artist_col = next((c for c in frame.columns if c in ALIASES["artist"]), None)
    if track_col is None or artist_col is None:
        raise ValueError(
            f"{path.name} must contain track and artist columns; found: {list(raw.columns)}"
        )

    # Turn mostly numeric text columns into numbers (including comma-formatted
    # stream totals), while leaving labels, identifiers, and musical keys alone.
    categorical = {track_col, artist_col, "key", "mode", "trackgenre", "genre", "isrc", "trackid", "albumname"}
    for col in frame.columns:
        if col in categorical:
            continue
        values = frame[col]
        text_values = values.astype("string").str.strip().replace("", pd.NA)
        parsed = pd.to_numeric(text_values.str.replace(",", "", regex=False), errors="coerce")
        present = int(text_values.notna().sum())
        if present and parsed.notna().sum() / present >= 0.90:
            frame[col] = parsed

    date_col = next((c for c in frame.columns if c in {"releasedate", "release_date"}), None)
    if date_col:
        parsed_dates = pd.to_datetime(frame[date_col], errors="coerce")
    elif {"releasedyear", "releasedmonth", "releasedday"}.issubset(frame.columns):
        date_parts = frame[["releasedyear", "releasedmonth", "releasedday"]].apply(
            pd.to_numeric, errors="coerce"
        ).astype("Int64")
        parsed_dates = pd.to_datetime(
            date_parts.rename(columns={"releasedyear": "year", "releasedmonth": "month", "releasedday": "day"}),
            errors="coerce",
        )
    else:
        parsed_dates = None
    if parsed_dates is not None:
        frame["release_date_clean"] = parsed_dates.dt.strftime("%Y-%m-%d")

    popularity_outliers = {}
    for col in frame.columns:
        if "popularity" not in col and col != "trackscore":
            continue
        numeric = pd.to_numeric(frame[col], errors="coerce").dropna()
        if len(numeric) >= 4:
            q1, q3 = numeric.quantile([0.25, 0.75])
            iqr = q3 - q1
            popularity_outliers[col] = int(((numeric < q1 - 1.5 * iqr) | (numeric > q3 + 1.5 * iqr)).sum())

    frame["_track_key"] = frame[track_col].map(norm_text)
    frame["_artist_key"] = frame[artist_col].map(artist_primary).map(norm_text)
    frame = frame[(frame["_track_key"] != "") & (frame["_artist_key"] != "")].copy()
    frame["track_key"] = frame["_track_key"] + "::" + frame["_artist_key"]

    # Aggregate duplicate title/primary-artist rows to one record. Preserve every
    # distinct genre label; keep the first non-empty value for other fields.
    dup_count = int(frame.duplicated("track_key", keep="first").sum())
    genre_cols = [c for c in frame.columns if c in {"trackgenre", "genre"}]
    keep_cols = [c for c in frame.columns if c not in {"_track_key", "_artist_key", "track_key"}]

    def first_nonempty(series: pd.Series):
        values = series.dropna()
        if values.empty:
            return pd.NA
        nonblank = values[values.astype(str).str.strip() != ""]
        return nonblank.iloc[0] if not nonblank.empty else pd.NA

    agg = {c: first_nonempty for c in keep_cols}
    for col in genre_cols:
        agg[col] = lambda s: " | ".join(sorted({str(v).strip() for v in s.dropna() if str(v).strip()}))
    clean = frame.groupby("track_key", as_index=False, sort=False).agg(agg)
    clean = clean.rename(columns={c: f"{name}__{c}" for c in keep_cols})
    # Ensure order and stable key pairing.
    clean = clean[["track_key"] + [c for c in clean.columns if c != "track_key"]]
    info = {
        "input_file": str(path.relative_to(ROOT)),
        "input_rows": original_rows,
        "usable_rows": int(len(frame)),
        "unique_tracks": int(len(clean)),
        "duplicate_track_artist_rows": dup_count,
        "missing_release_dates": int(parsed_dates.isna().sum()) if parsed_dates is not None else None,
        "popularity_iqr_outliers": popularity_outliers,
    }
    return clean, info


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-download", action="store_true", help="Fail if a source CSV is missing")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)

    try:
        frames = {}
        quality = {}
        for name, config in SOURCES.items():
            path = download_if_missing(name, config, not args.no_download)
            frames[name], quality[name] = prepare_source(name, path)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    # Outer joins retain unmatched tracks from all three sources. Every source
    # keeps its own prefixed columns so conflicting measurements are not hidden.
    final = frames["spotify2023"]
    for name in ("genres", "spotify2024"):
        final = final.merge(frames[name], on="track_key", how="outer", validate="one_to_one")
    final.insert(0, "track_id", [f"track_{i:06d}" for i in range(1, len(final) + 1)])
    final = final.sort_values("track_key", kind="stable").reset_index(drop=True)

    # Match and availability counts make the outer-join coverage transparent.
    for name, frame in frames.items():
        cols = [c for c in frame.columns if c != "track_key"]
        quality[name]["matched_tracks_in_final"] = int(final[cols].notna().any(axis=1).sum())
    quality["final"] = {
        "rows": int(len(final)),
        "columns": int(len(final.columns)),
        "distinct_track_keys": int(final["track_key"].nunique()),
        "rows_with_all_three_sources": int(
            sum(final[[c for c in final.columns if c.startswith("spotify2023__")]].notna().any(axis=1)
                & final[[c for c in final.columns if c.startswith("genres__")]].notna().any(axis=1)
                & final[[c for c in final.columns if c.startswith("spotify2024__")]].notna().any(axis=1))
        ),
    }

    out_csv = PROCESSED / "final_spotify_tracks.csv"
    out_report = PROCESSED / "data_quality_report.json"
    final.to_csv(out_csv, index=False, encoding="utf-8-sig")
    out_report.write_text(json.dumps(quality, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Created {out_csv.relative_to(ROOT)} ({len(final):,} rows, {len(final.columns):,} columns)")
    print(f"Created {out_report.relative_to(ROOT)}")
    print("Join key: normalized track title + primary credited artist; unmatched tracks are retained.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


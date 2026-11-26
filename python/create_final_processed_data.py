"""Create a compact, analysis-ready CSV from the merged Spotify source file."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data" / "processed" / "final_spotify_tracks.csv"
OUTPUT = ROOT / "data" / "processed" / "final_processed_data.csv"
REPORT = ROOT / "data" / "processed" / "final_processed_data_quality.json"


def series(df: pd.DataFrame, column: str) -> pd.Series:
    if column in df.columns:
        return df[column]
    return pd.Series(pd.NA, index=df.index, dtype="object")


def first_available(df: pd.DataFrame, *columns: str) -> pd.Series:
    result = pd.Series(pd.NA, index=df.index, dtype="object")
    for column in columns:
        result = result.combine_first(series(df, column))
    return result


def numeric(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def parse_artist(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    text = str(value).strip()
    if text.startswith("["):
        try:
            artists = json.loads(text.replace("'", '"'))
        except (json.JSONDecodeError, TypeError):
            try:
                artists = ast.literal_eval(text)
            except (ValueError, SyntaxError):
                artists = None
        if isinstance(artists, list):
            return ", ".join(str(a).strip() for a in artists if str(a).strip()) or pd.NA
    return text


def feature(df: pd.DataFrame, genre_col: str, chart_col: str, *, percent=False) -> pd.Series:
    primary = numeric(series(df, genre_col))
    fallback = numeric(series(df, chart_col))
    if percent:
        fallback = fallback / 100.0
    return primary.combine_first(fallback)


def main() -> None:
    if not INPUT.exists():
        raise FileNotFoundError(f"Run python/clean_and_merge.py first; missing {INPUT}")

    df = pd.read_csv(INPUT, encoding="utf-8-sig", low_memory=False)
    out = pd.DataFrame(index=df.index)
    out["track_id"] = series(df, "track_id")
    out["track_key"] = series(df, "track_key")
    out["track_name"] = first_available(
        df, "genres__trackname", "spotify2024__track", "spotify2023__trackname"
    )
    artist = first_available(
        df, "genres__artists", "spotify2024__artist", "spotify2023__artistsname"
    )
    out["artist_name"] = artist.map(parse_artist)
    out["album_name"] = first_available(df, "spotify2024__albumname", "genres__albumname")

    date_2024 = pd.to_datetime(series(df, "spotify2024__release_date_clean"), errors="coerce")
    date_2023 = pd.to_datetime(series(df, "spotify2023__release_date_clean"), errors="coerce")
    release_date = date_2024.combine_first(date_2023)
    out["release_date"] = release_date.dt.strftime("%Y-%m-%d")
    year_from_date = release_date.dt.year
    out["release_year"] = year_from_date.combine_first(numeric(series(df, "spotify2023__releasedyear")))
    out["genre"] = series(df, "genres__trackgenre")
    out["artist_count"] = numeric(series(df, "spotify2023__artistcount"))

    out["spotify_streams_2023"] = numeric(series(df, "spotify2023__streams"))
    out["spotify_streams_2024"] = numeric(series(df, "spotify2024__spotifystreams"))
    out["spotify_streams"] = out["spotify_streams_2024"].combine_first(out["spotify_streams_2023"])
    out["streams_source"] = pd.Series(pd.NA, index=df.index, dtype="object")
    out.loc[out["spotify_streams_2023"].notna(), "streams_source"] = "spotify_2023_dataset"
    out.loc[out["spotify_streams_2024"].notna(), "streams_source"] = "spotify_2024_dataset"

    pop_2024 = numeric(series(df, "spotify2024__spotifypopularity"))
    pop_genres = numeric(series(df, "genres__popularity"))
    out["popularity"] = pop_2024.combine_first(pop_genres)
    out["popularity_source"] = pd.Series(pd.NA, index=df.index, dtype="object")
    out.loc[pop_genres.notna(), "popularity_source"] = "genre_tracks_dataset"
    out.loc[pop_2024.notna(), "popularity_source"] = "spotify_2024_dataset"
    out["track_score_2024"] = numeric(series(df, "spotify2024__trackscore"))
    out["spotify_all_time_rank_2024"] = numeric(series(df, "spotify2024__alltimerank"))

    # Audio features are standardized to 0..1. The 2023 chart source stores
    # percentage features on a 0..100 scale; the genre source stores 0..1.
    for name in ("danceability", "energy", "valence", "acousticness", "instrumentalness", "liveness", "speechiness"):
        out[name] = feature(
            df, f"genres__{name}", f"spotify2023__{name}", percent=True
        )
    out["tempo_bpm"] = numeric(series(df, "genres__tempo")).combine_first(
        numeric(series(df, "spotify2023__bpm"))
    )
    out["loudness_db"] = numeric(series(df, "genres__loudness"))
    out["musical_key"] = first_available(df, "genres__key", "spotify2023__key")
    mode = first_available(df, "genres__mode", "spotify2023__mode")
    mode_text = mode.astype("string").str.strip().str.lower()
    out["mode"] = mode_text.replace({"1": "major", "1.0": "major", "0": "minor", "0.0": "minor"})

    explicit = first_available(df, "spotify2024__explicittrack", "genres__explicit")
    explicit_text = explicit.astype("string").str.strip().str.lower()
    out["explicit"] = explicit_text.map(
        lambda value: True if value in {"true", "1", "1.0", "yes"} else
        (False if value in {"false", "0", "0.0", "no"} else pd.NA)
    ).astype("boolean")

    out["spotify_playlist_count_2023"] = numeric(series(df, "spotify2023__inspotifyplaylists"))
    out["spotify_playlist_count_2024"] = numeric(series(df, "spotify2024__spotifyplaylistcount"))
    out["spotify_playlist_reach_2024"] = numeric(series(df, "spotify2024__spotifyplaylistreach"))
    out["youtube_views_2024"] = numeric(series(df, "spotify2024__youtubeviews"))
    out["tiktok_views_2024"] = numeric(series(df, "spotify2024__tiktokviews"))
    out["apple_playlist_count_2024"] = numeric(series(df, "spotify2024__applemusicplaylistcount"))
    out["deezer_playlist_count_2024"] = numeric(series(df, "spotify2024__deezerplaylistcount"))

    genre_features = ["genres__danceability", "genres__energy", "genres__valence", "genres__tempo"]
    chart_features = ["spotify2023__danceability", "spotify2023__energy", "spotify2023__valence", "spotify2023__bpm"]
    has_genre_values = df[[c for c in genre_features if c in df.columns]].notna().any(axis=1)
    has_chart_values = df[[c for c in chart_features if c in df.columns]].notna().any(axis=1)
    out["audio_feature_source"] = pd.Series(pd.NA, index=df.index, dtype="object")
    out.loc[has_chart_values, "audio_feature_source"] = "spotify_2023_dataset"
    out.loc[has_genre_values, "audio_feature_source"] = "genre_tracks_dataset"
    out.loc[has_genre_values & has_chart_values, "audio_feature_source"] = "genre_tracks_dataset; spotify_2023_dataset fallback"

    out["has_2023_chart_data"] = series(df, "spotify2023__streams").notna()
    out["has_genre_data"] = series(df, "genres__trackgenre").notna()
    out["has_2024_platform_data"] = series(df, "spotify2024__track").notna()

    # Convert release year to nullable integer; retain missing values as blank.
    out["release_year"] = pd.to_numeric(out["release_year"], errors="coerce").round().astype("Int64")
    out = out.drop_duplicates(subset="track_key", keep="first")
    out = out.sort_values(["spotify_streams", "track_name"], ascending=[False, True], na_position="last")
    out.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    quality = {
        "input_file": str(INPUT.relative_to(ROOT)),
        "output_file": str(OUTPUT.relative_to(ROOT)),
        "rows": int(len(out)),
        "columns": int(len(out.columns)),
        "duplicate_track_keys_removed": int(len(df) - len(out)),
        "rows_with_stream_counts": int(out["spotify_streams"].notna().sum()),
        "rows_with_genre": int(out["genre"].notna().sum()),
        "rows_with_audio_features": int(out["audio_feature_source"].notna().sum()),
        "rows_with_release_year": int(out["release_year"].notna().sum()),
        "rows_with_all_three_sources": int(
            (out["has_2023_chart_data"] & out["has_genre_data"] & out["has_2024_platform_data"]).sum()
        ),
        "notes": [
            "Spotify stream counts from 2023 and 2024 sources are retained in separate columns.",
            "spotify_streams prefers the 2024 value and falls back to the 2023 value; do not add the two source columns together.",
            "Audio features are normalized to 0..1; 2023 percentage fields are divided by 100.",
            "Rows from unmatched datasets are retained, so many tracks will have missing values for some source-specific fields.",
        ],
    }
    REPORT.write_text(json.dumps(quality, indent=2), encoding="utf-8")
    print(f"Created {OUTPUT.relative_to(ROOT)} ({len(out):,} rows, {len(out.columns)} relevant columns)")
    print(f"Created {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

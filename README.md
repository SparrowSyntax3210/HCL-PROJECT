# Music Streaming Trends Analysis

## Project structure

- `data/raw/` — original source datasets; keep these unchanged.
- `data/processed/` — cleaned, merged CSV and generated quality report.
- `notebooks/` — exploratory analysis notebooks.
- `python/` — reusable cleaning and analysis scripts.
- `reports/` — findings and data-quality notes.
- `docs/` — problem statement, KPI definitions, and architecture notes.
- `server/` — MERN Express API, controllers, and models.
- `client/` — React pages and components.
- `public/data/` — optional frontend-ready static summaries.

## Build the combined dataset

From the project root, run:

```powershell
python -m pip install -r requirements.txt
python python/clean_and_merge.py
python python/create_final_processed_data.py
python python/build_dashboard.py
```

Open `web/index.html` in a browser to view the standalone single-page dashboard. It includes filters, KPI cards, artist and genre charts, yearly audio-feature trends, feature/popularity correlations, data quality, insights, and a searchable track table. `web/dashboard_data.json` is also generated as a compact data artifact.

The script downloads missing public CSVs into `data/raw/`, keeps raw files unchanged, and writes:

- `data/processed/final_spotify_tracks.csv`
- `data/processed/data_quality_report.json`
- `data/processed/final_processed_data.csv`
- `web/index.html` and `web/dashboard_data.json`

It joins tracks using normalized title plus the first credited artist, keeps unmatched source rows, prefixes source-specific columns, combines duplicate genre labels, and records duplicate, missing-date, and popularity-outlier counts. Review the report and validate matches before using cross-source comparisons. The input datasets cover different track selections and collection periods, so the resulting file is not a complete Spotify catalog.

## Sources

- `spotify-2023.csv`: [Most Streamed Spotify Songs 2023 (Kaggle)](https://www.kaggle.com/datasets/nelgiriyewithana/top-spotify-songs-2023); the script uses a public GitHub mirror for automated download. It contains streams and audio features.
- `spotify_tracks_genres.csv`: [Spotify Tracks Dataset (Hugging Face)](https://huggingface.co/datasets/deekshirao/spotify-tracks-dataset); contains genre labels and audio features, but no stream counts.
- `Most Streamed Spotify Songs 2024.csv`: already supplied in this project and copied into `data/raw/`; contains streams, popularity, artist names, release dates, and platform metrics, but no audio features or genre labels.

The supplied 2024 CSV uses a Windows Western encoding and is readable with `encoding="cp1252"`. The script detects the encoding and writes the final CSV as UTF-8 with BOM for spreadsheet compatibility.

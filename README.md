# 🗺️ Historical Basemaps Cleaned

This project provides a **cleaning and normalization pipeline** for the historical basemaps dataset from [aourednik/historical-basemaps](https://github.com/aourednik/historical-basemaps).
The goal is to make the GeoJSON files **more consistent, usable, and reliable** for research, visualization, and exploration.

AI assistance was used during this project.

---

## ✨ Features

### Cleaning

The cleaning script (`scripts/clean_geojson.py`) performs the following operations:

- 🚫 Removes features without a `NAME`.
- 🧹 Cleans and normalizes feature properties.
- ❌ Drops unused fields (e.g. `ABBREVN`).
- 🔄 Renames fields for consistency:

  - `BORDERPRECISION` → `BORDER_PRECISION`
  - merges `PARTOF` and `SUBJECTO` → `PART_OF`

- 🗂️ Deduplicates features by `NAME` and merges their geometries.
- 📐 Flattens geometries to ensure valid `Polygon` or `MultiPolygon` output.
- 📏 Ensures all `BORDER_PRECISION` values are `1`, `2`, or `3` (defaults to `1`).
- ✂️ Trims whitespace in text fields (`NAME`, `PART_OF`).
- 📝 Generates a report (`reports/clean_report.txt`) with details per year and overall summary.

### Fixing inaccuracies with LLMs

To be done...

---

## 📂 Project Structure

```
.
├── data_raw/      # Original GeoJSON files (input)
├── data_clean/    # Cleaned GeoJSON files (output)
├── reports/       # Cleaning reports per run
├── scripts/       # Cleaning scripts
└── README.md
```

---

## 🚀 Usage

1. Clone this repository (or fork it):

```bash
git clone https://github.com/Uspectacle/historical-basemaps-cleaned.git
cd historical-basemaps-cleaned
```

2. Create the environment and install dependencies:

```bash
conda env create -f environment.yml
conda activate hb_clean
```

3. Place the original raw GeoJSON files in `data_raw/`.

4. Run the cleaning script:

```bash
python scripts/clean_geojson.py
```

5. Find:

   - ✅ Cleaned files in `data_clean/`
   - 📊 A full report in `reports/clean_report.txt`

---

## 📊 Report (excerpt)

```
OVERALL SUMMARY
---------------
Total features before: 17523
Total features after:  9919
Total removed features without NAME: 7310
Total countries merged (had duplicates): 192
Total border precision fixed (set to 1): 4
```

---

## 🤝 Contributing

Suggestions, issues, and pull requests are welcome!
If you have expertise in history or historical geography, your feedback would be especially valuable.

You can either:

- Open an issue here
- Submit a pull request on this repository
- Or, if appropriate, propose a PR to the original [historical-basemaps](https://github.com/aourednik/historical-basemaps) project

---

## 📜 License

This project follows the same license as the original [historical-basemaps](https://github.com/aourednik/historical-basemaps) dataset.
**GNU General Public License v3.0** – see [LICENSE](LICENSE) for details.

# Zippto Night Owl | Decision Analytics

**Recommendation:** discontinue blanket free night delivery; do not expand the window. Keep only a tightly monitored optimization pilot in Bengaluru, which is closest to break-even. Night demand is real, but full contribution is negative in all four cities.

## Submission assets
- [Decision report (PDF)](report/zippto_report.pdf): cleaning audit, margin build-up, experiment inference, novelty, bonus analyses, all 12 answers with exact queries.
- [One-page CFO memo](report/cfo_memo.pdf)
- [Answer table](outputs/answer_table.md) and [SQLite queries](sql/answers.sql)
- [Streamlit dashboard](app.py): city, hour band, week, and experiment group filters; KPI cards, hourly/weekly trends, contribution waterfall and store/hour/order drill-down.
- [ETL](src/prepare.py), [statistics](src/analyze.py), [robustness](src/robustness.py), [unit tests](tests/test_project.py)

## Results at a glance

| Question | Result |
|---|---|
| Clean delivered orders, all 16 weeks | 316,981 |
| Net GMV since launch, ranked | Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52 |
| Night share | 16.8904% |
| Gross AOV | Night ₹475.08; day ₹575.30 |
| On-time | Night 80.3122%; day 66.5840% |
| CM/order (cost sheet) | Night −₹21.52; day +₹97.17 |
| Worst city, night CM/order | Hyderabad −₹52.14 |
| Night repeat | 85.7159% |
| Refund rate by value | Night 2.7188%; day 1.8104% |
| Duplicate rows removed | 3,702 |
| UTC raw rows | 102,224 |
| Night orders per assigned user | Free 0.746706; control 0.650129; lift +14.8550% |

## Run dashboard locally (Windows/macOS/Linux)

Requires Python 3.11 or 3.12. The included compact clean order fact, assignment data and CSV output tables make dashboard startup independent of raw data download.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the localhost URL Streamlit prints, typically http://localhost:8501.

## Reproduce the entire analysis

Inputs are the exact Zippto Night Owl v1.1 dataset from the challenge. The raw archive is not committed. Extract the supplied CSV/JSON files into `data/raw/` or use `--download`:

```bash
python src/prepare.py --download
# Or, for already-extracted inputs:
python src/prepare.py --raw data/raw
python src/analyze.py
python src/robustness.py
python src/report.py
python -m unittest discover -s tests -v
```

`data/zippto.sqlite` is generated locally (ignored by Git). Open it using DB Browser for SQLite or Python's sqlite3 and execute `sql/answers.sql`. The clean parquet, assigned user parquet, calendar ledger and audit JSON are included for reproducibility.

The PDF-generation script uses locally available DejaVu fonts under /usr/share/fonts/truetype/dejavu; on Windows, install DejaVu Sans and update the font path, or use the supplied ready-generated PDFs. The dashboard does not require these fonts.

## Definitions and analytical decisions
- Order grain = unique normalized delivered order ID; raw exact duplicates and formatting variants reconciled after normalizing timestamps/city.
- Night = 00:00 inclusive, 04:00 exclusive IST; post-launch 28 Sep to 22 Nov (inclusive) 2026. UTC conversion adds +05:30. Refunds are timed by original delivery, even if the refund event posts after the window.
- GMV gross; net GMV gross less linked refunds. AOV uses gross GMV.
- Cost sheet formula: net revenue = 0.22 × (GMV − discount) + fee. CM = revenue − rider cost − ₹7 packing − store overhead. A refund-adjusted alternative applies 22% to net GMV less discount; night = −₹24.36/order, day = +₹94.88/order. This sensitivity is kept separate from the literal formula.
- Fixed cost calendar: 16 enabled stores × 56 launch nights × ₹2,300 = ₹2,060,800. Each active store-night is allocated directly across its night orders; empty store-night cost would be pooled within city-night. No empty store-night is observed, but all 896 store-nights were included.
- ITT includes all 42,000 assigned customers including zeros. Welch user-level CIs for means; delta method for ratio outcomes. Report adjusted estimates with pre-period customer covariates and HC1 SE. Neither conditional AOV nor post-launch night-user cohorts should be interpreted as pure causal effects on a fixed buyer cohort.
- Bonus: night users show no clear daytime acceleration, and randomized daytime frequency is not significant. Forecast baseline = 3,570 night orders/week, weeks 17–20, weak holdout evidence.

## Publish for the challenge (requires your accounts)

Create a **new public GitHub repo after the challenge unlocks**. Keep the dataset usage terms in mind before publishing derived rows; the supplied IDs are pseudonymous dataset identifiers, and raw uploads are excluded. This submission assumes the challenge allows publishing derived artifacts as requested. If it does not, switch the dashboard to generate the clean fact at startup from the challenge dataset.

Option A: GitHub CLI (run from the extracted project root after authenticating):

```bash
gh auth login
git init
git add .
git commit -m "Zippto Night Owl analysis and dashboard"
git branch -M main
gh repo create zippto-night-owl --public --source=. --remote=origin --push
```

Option B: GitHub web UI: create a public repository, then upload the project files or push from your terminal.

**Streamlit Community Cloud:** sign in at https://share.streamlit.io/ with the same GitHub account, choose Create app > existing repository, choose `zippto-night-owl`, branch `main`, entrypoint `app.py`, and deploy. Use the resulting public `*.streamlit.app` URL. Test the link in an incognito window.

Submit the GitHub repo URL, dashboard URL, and GitHub public file URL for `report/zippto_report.pdf` (e.g. the URL you actually see when opening that file in your repository). Do not submit placeholder URLs. Verify all three open without sign-in.

## Source and audit files
- Challenge dataset v1.1: https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip
- `data/audit.json`: raw and cleaned counts, city alias prevalence, UTC impact, refund links, fixed-cost total.
- `data/store_nights.csv`: full 896-row store-night calendar.
- `outputs/economics_city_hour.csv`: granular contribution by city and actual IST hour; `outputs/economics_city_band.csv`: city × night/day.
- `outputs/experiment.csv`, `outputs/weekly_experiment.csv`, `outputs/experiment_day.csv`, `outputs/experiment_all.csv`, `outputs/covariate_adjustment.csv`: experiment readouts.
- `outputs/day_habit.csv`, `outputs/forecast.csv`: bonus.
- `outputs/validation.txt`: actual test results.

## Walkthrough preparation
1. **Why not drop duplicate rows directly?** 1,133 exact replicas are only part of 3,702 repeated IDs. Mixed UTC/IST and inconsistent cities create 2,569 non-exact replicas. After normalization business-field conflicts are zero.
2. **What does night margin include?** Gross margin on discounted goods plus fee, less hourly rider/packing, and every enabled store-night cost. All 896 are in the calendar, even if one were empty. Explicit refund-adjustment sensitivity preserves the conclusion.
3. **Could the trial be wrong?** Small baseline imbalances, possible spillover/capacity effects and eight-week duration. All assigned users included; city/SRM checks and covariate-adjusted robustness support the frequency result. Weekly effect decays and margin loss is material.
4. **AI judgment:** AI generated candidate ETL/SQL/statistical code. Initial exact duplicate count was inadequate; ID-level normalized validation corrected it. Rerun the tests yourself and inspect outputs before signing off.

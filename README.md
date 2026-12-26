# Predictive Customer Intelligence

Explore how a shopper's clickstream becomes a prediction and a recommended action. A demo audio store records views, cart additions and simulated purchases. A separate dashboard lets you inspect individual journeys, model explanations, funnel drop-off and recorded decisions.

![Strata dashboard showing historical RetailRocket engagement](phase4/screenshots/overview.png)

## Try it locally

Use Python 3.12. The repository includes the fitted models and evaluation reports. Training is optional. Only load joblib artifacts from a source you trust.

```powershell
# Run from the cloned repository root
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m phase2.app
```

Open the [demo store](http://127.0.0.1:5050/), view a product and add it to your bag. Start the dashboard in a second terminal from the same directory.

```powershell
.\.venv\Scripts\python.exe -m phase4.app
```

Open the [dashboard](http://127.0.0.1:5051/) and select **Live demo · SQLite**. The overview defaults to live data if the historical file is missing. The store creates a local database on first launch. The dashboard reads it without recording new interventions. Both servers are intended for local use.

Run `python -m unittest discover -s tests -v` in the environment at any time. Two tests require external data and skip when their inputs are absent.

## What you can explore

| Component | Implementation | Guide |
|---|---|---|
| Behaviour prediction | 12 features, chronological validation, three XGBoost models | [Training and evaluation](PHASE1_README.md) |
| Demo storefront | Flask, SQLite, JavaScript and a simulated checkout | [Store and API](PHASE2_README.md) |
| Next-best action | Prioritized rules, cooldowns, exposure and response logs | [Decision policy](PHASE3_README.md) |
| Strata dashboard | Interactive SVG charts, TreeSHAP explanations and CSV exports | [Analytics](PHASE4_README.md) |
| Customer simulator | Seven bot profiles, controllable sessions and isolated SQLite activity | [Run the simulator](SIMULATOR_README.md) |

[Customer profile](phase4/screenshots/customers.png) · [Action centre](phase4/screenshots/actions.png) · [Model comparison](phase4/screenshots/models.png) · [Funnel](phase4/screenshots/funnel.png) · [Mobile view](phase4/screenshots/mobile.png)

## Historical data and reproduction

Obtain the [RetailRocket recommender system dataset](https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset) under its source terms. Place the extracted events.csv at `data/raw/events.csv` and restart the dashboard for the historical views. Raw clickstreams, derived visitor records, cookies and local SQLite databases are excluded from Git.

The reference file contains 2,756,101 events. To rebuild the 3,988,837-row training cache for the full test suite or retraining, run the following from the repository root. This step takes time and is unnecessary for the live demo.

```powershell
.\.venv\Scripts\python.exe -m phase1.prepare
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Optional retraining with `python -m phase1.run` creates a separate timestamped directory. The demo stays pinned to run01. Running the legacy temporal training script directly can overwrite the original reports and models.

## Held-out results

| Task | Validation-selected threshold | Precision | Recall | F1 | Average precision | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|
| Purchase intent, 7 days | 0.6763 | 0.2050 | 0.1616 | 0.1807 | 0.1153 | 0.8585 |
| Conversion, 7 days | 0.6858 | 0.2533 | 0.1833 | 0.2127 | 0.1328 | 0.8829 |
| Inactivity, 30 days | 0.5981 | 0.9668 | 0.9737 | 0.9702 | 0.9773 | 0.6990 |

Scores are uncalibrated. Purchase and conversion recall remain low. Inactivity is common, so the churn model was selected using macro F1 and scored 0.5999 on a single test date. See the [comparison report](artifacts/phase1/run01/comparison.csv) for baselines and confusion counts. Recommendations are rule-based. No causal effect on purchases has been established.

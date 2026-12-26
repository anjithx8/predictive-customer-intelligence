# RetailRocket Phase 1

## Run01 results

All 3,988,837 cached visitor snapshots matched raw history and outcomes. XGBoost won each validation comparison. The first two rows use F1, the last uses macro F1. Thresholds below are rounded for display. Use the full values in the saved bundles.

| Task | Validation | Threshold | Best original test (RF) | New test at 0.5 | New test tuned | Test AP | Test ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| Intent | .1496 | .676260 | .0311 | .1393 | .1807 | .1153 | .8585 |
| Conversion | .1535 | .685794 | .0353 | .1231 | .2127 | .1328 | .8829 |
| Churn | .6014 | .598123 | .5336 | .5923 | .5999 | .9773 | .6990 |

Intent flagged 595 of 1,054,649 snapshots and caught 122 of 755 positives. Conversion flagged 225 and caught 57 of 311 positives. Precision increased to 20.50% and 25.33% while recall fell to 16.16% and 18.33%, respectively. Original Random Forest recall was 34.57% and 30.23%. These gains combine training changes and threshold tuning. The top 1% by score contained about 40 and 46 times the population positive rate respectively.

On August 18, 321,117 of 334,699 visitors were inactive over the next month. Always predicting churn achieved .9793 positive F1 and .4896 macro F1. Selected churn positive F1 was .9702. The model correctly identified only 2,858 of 13,582 returning visitors. The single-session rule reached .5602 macro F1. Original XGBoost slightly exceeded the new model on churn AP (.9774) and ROC-AUC (.6993). The improvement is in the classification decision, with little evidence of better churn ranking.

The six original seven-day models reproduced archived precision and recall, with AP and ROC-AUC differences below 0.00000001. Churn comparisons use only the common final snapshot. See [all metrics and confusion counts](artifacts/phase1/run01/comparison.csv), [audit](artifacts/phase1/run01/audit.csv) and [validation metadata](artifacts/phase1/run01/metadata.json).

Run from the project root on Python 3.12. The checked run used pandas 3.0.5, scikit-learn 1.9.1, XGBoost 3.4.1 and matplotlib 3.11.1. See artifacts/phase1/run01/metadata.json for numerical library versions, fitted settings and validation scores.

```powershell
python -m phase1.run
python -m unittest discover -s tests -v
```

Each execution creates a new UTC timestamped folder under artifacts/phase1. The first execution used separate audit, fit and evaluation commands in run01. Original data, reports and joblib files are inputs. Only load trusted local model files. Use the module command above because the legacy pipeline regenerates the dataset and writes the original paths.

## Prediction contract

```python
from phase1.predict import CustomerPredictor
from phase1.audit import history_features
import pandas as pd

predictor = CustomerPredictor()  # pinned to run01, or pass a run directory as a pathlib.Path
events = pd.read_csv("data/raw/events.csv").sort_values(["visitorid", "timestamp"])
features = history_features(events, pd.Timestamp("2015-08-18"))
one = predictor.predict(features.iloc[0].to_dict())
batch = predictor.predict_batch(features.head(10))
```

For deployment supply only relevant visitor history. Use UTC epoch milliseconds, integer visitorid and itemid, and event values view, addtocart or transaction. Pass a timezone-naive UTC cutoff. The input must be sorted by visitor and timestamp. Each output corresponds to the input row in order. Each task returns score, threshold and an integer prediction (score >= threshold). These class-weighted scores have no probability calibration. Use the same feature function for offline and online scoring. The standalone 10-feature export has different rate definitions and lacks temporal fields.

Features cover [cutoff minus 30 days, cutoff). Include only visitors with at least one event. Sessions restart after a gap strictly greater than 1,800 seconds and are clipped to history. Preserve raw duplicates for parity.

| Fields | Definition |
|---|---|
| total_events, num_views, num_addtocart, num_transactions | Event counts, including individual transaction rows |
| num_unique_items, active_days | Distinct items and UTC calendar dates |
| num_sessions | Distinct sessions |
| avg_events_per_session | Total events divided by sessions |
| avg_session_duration_sec | Mean last minus first timestamp per session, including zeros |
| view_to_cart_rate | Cart events divided by max(views, 1) |
| cart_to_purchase_rate | Transaction events divided by max(cart events, 1) |
| recency_days | Fractional days since last event |

Rates may exceed one. IDs and snapshot dates never enter the feature matrix. Cached inputs are read as float32. The audit independently compares all feature rows with a relative tolerance of 0.000002, verifies visitor eligibility and checks labels exactly.

## Evaluation design

All dates are weekly cutoffs in 2015. Outcomes cover [cutoff, cutoff plus horizon). The last outcome window ends September 17, before the September 18 end of the raw log.

| Task | Outcome | Train | Validation | Test |
|---|---|---|---|---|
| Intent | Any cart or transaction in 7 days | Jun 2–Jul 14 | Jul 21, 28 | Aug 4, 11, 18 |
| Conversion | Any transaction in 7 days | Jun 2–Jul 14 | Jul 21, 28 | Aug 4, 11, 18 |
| Churn | No event in 30 days | Jun 2, 9 | Jul 14 | Aug 18 |

Every previous partition's outcomes mature before or at the next cutoff. Churn skips four snapshots at each boundary. Fixed legacy models are evaluated on the same rows as candidates within each task. Original churn training outcomes overlap the new validation period, so legacy models are excluded from selection. Prior project reports already exposed aggregate test performance. This is a retrospective comparison.

Fit preprocessing only on training rows. Logistic regression uses balanced weights, Random Forest uses balanced bootstrap weights, XGBoost uses the square root of the negative to positive training count ratio and validation AUCPR early stopping. The latter metric uses XGBoost's implementation. Reported PR-AUC uses average precision to match the original reports. Select the maximum validation F1 for each seven-day task and macro F1 for churn, scanning distinct score thresholds with ties kept together. Higher thresholds win tied objectives. Select the best validation model, freeze it without refitting and then evaluate the test rows. The same validation data drive early stopping, threshold and model selection, so validation performance may be optimistic.

In comparison.csv, default is the estimator decision at 0.5, validation uses the locked threshold. Confusion matrices are [[tn, fp], [fn, tp]]. Negative AP ranks the opposite class using negated scores. Random ranking has expected precision equal to prevalence. Precision and lift at the top 1%, 5% and 10% use fractional allocation for boundary ties. PR plots are downsampled for display only. Constant baselines cover both classes. The recency rule flags the most recent seven days for the purchase tasks and at least 14 days of inactivity for churn. The second rule flags any prior cart or, for churn, only one session.

## Limits

The dataset contains 460 exact duplicate rows. The first snapshot lacks 10,804 seconds of history. Both are retained for cache and benchmark consistency. Visitors recur across weeks and history overlaps, so rows are dependent. This measures future activity among previously active visitors. It does not estimate first-visit performance or intervention effects. Purchase intent is a proxy that includes conversion. Churn measures temporary inactivity and has just one validation and one test date. A longer log is needed for temporal stability checks. Validate calibration and decision costs before using scores for business actions.

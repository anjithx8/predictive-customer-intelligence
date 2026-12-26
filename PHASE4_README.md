# Strata — Customer Intelligence Dashboard

The **Simulator** tab runs independent shopper sessions. Select **Simulated · Bots** to inspect synthetic activity separately from store visitors. Only simulator controls write to the isolated bot database. See the [simulator guide](SIMULATOR_README.md) for controls, reset safeguards and updated test results.

[Desktop overview](phase4/screenshots/overview.png) · [Mobile overview](phase4/screenshots/mobile.png) · [Customer profile](phase4/screenshots/customers.png) · [Action centre](phase4/screenshots/actions.png) · [Model comparison](phase4/screenshots/models.png) · [Funnel](phase4/screenshots/funnel.png)

## Start locally

Use the existing Python 3.12 environment in the project root. The dashboard reuses Flask, pandas, NumPy, XGBoost, joblib and the Phase 1 scikit-learn environment. It uses local HTML, CSS, JavaScript and SVG, with no CDN, build step or additional packages.

In one PowerShell terminal run the dashboard.

```powershell
python -m phase4.app
```

Open [Strata](http://127.0.0.1:5051/). The first historical request loads the raw event log into memory. Allow a few seconds for this and for first-time scoring. Existing SQLite history is available without starting the store. To generate new activity, start the storefront in another terminal.

```powershell
python -m phase2.app
```

Open [Mono Supply](http://127.0.0.1:5050/), browse an item, add it to the bag and optionally complete a simulated order. Select **Live demo · SQLite** in Strata. Live pages request fresh data every 15 seconds while visible. Refresh pauses during date selection and customer search. The refresh button fetches immediately. Use Ctrl+C in each terminal to stop. Existing servers do not need a second launch.

## Reading the dashboard

- **Overview** defaults to August 19 through September 17, 2015, the last 30 complete UTC days in the archive. Choose a different date range or use the 7-day and 30-day shortcuts. Historical and live ranges are independent. The historical boundary dates May 3 and September 18 have partial coverage. Live today is also incomplete. Date endpoints are inclusive. The maximum selection is 366 days.
- Visitors are distinct IDs with events. Sessions use a gap strictly greater than 30 minutes, computed before filtering. A session spanning midnight can count on both days but only once for the range. Transactions count distinct order IDs. Conversion is distinct purchasing visitors divided by active visitors. Zero visitors gives an undefined rate. Daily unique counts should not be added to obtain unique range totals.
- KPI changes compare against the immediately preceding equal-length period when prior history exists. Changes are relative percentages, including conversion rate. A zero denominator hides the change. Hover the chart and switch metrics for daily detail. The feed shows the eight most recent records within the chosen range.
- **Customers** lists visitors active during both the filter period and the 30-day observation window ending at the selected cutoff. Today's live cutoff uses request time. A visitor without events has no score. Search by exact visitor ID within the selected source. Choose a threshold segment or click a customer ID. The top row is inspected by default. Segments overlap and are not intervention eligibility rules. The profile shows all 12 features over the model window and up to 200 recent events from the filter period. The model window may extend before the display range. Early historical windows can be incomplete.
- Native XGBoost TreeSHAP uses the selected model's best iteration. The base margin plus signed contributions reproduces the raw model margin. Its logistic transform yields the displayed score. Scores are uncalibrated. The feature contributions describe model behaviour and provide no evidence that changing a feature would change an outcome.
- **Action centre** uses only Phase 3 SQLite records. It shows logged decisions rather than triggering new recommendations. Filter by action. Feedback totals use decisions created in range and responses recorded to date. Treatment and control counts use assignment timestamps independently of the action filter. Assignments, decisions, exposures and responses are distinct. An older decision may already be expired or superseded. The store does not automatically deliver interventions. Empty groups or zero exposures are expected without explicit tracking. See [Phase 3](PHASE3_README.md).
- **Models** uses fixed RetailRocket run01 test results, independent of date filters. The summary compares selected XGBoost with original XGBoost. The full table includes all original models, revised models under both threshold policies, and baselines. Switch tasks and select any row to inspect a confusion matrix. Open the saved precision–recall image at full size by clicking it. PR-AUC denotes average precision. The churn test covers one date only. See [Phase 1](PHASE1_README.md).
- **Funnel** counts event rows, including one transaction row per product in demo orders. The sequential chart requires a view followed by an addition followed by a purchase within a session, across products. The abandonment denominator includes all sessions with cart additions, even without a recorded view. A session counts as abandoned if no transaction follows its first addition inside the filter. Same-time records use source order. Recent or truncated sessions can still convert. This descriptive definition differs from Phase 3's idle-cart reminder policy.
- **Export CSV** downloads the current daily overview, customer page (up to 25 visitors with features and scores), filtered decisions, selected task results or funnel product rows. Product views list up to 100 products ranked by views. Sorting reorders that subset. Export filenames identify source and section.

## Components and limitations

- phase4/app.py provides localhost-only Flask routes for overview, customers, actions, models and funnel. It opens phase2/local/store.sqlite3 in read-only mode. A missing database yields empty live results. It never calls the store's state-changing GET endpoints.
- phase4/metrics.py prepares archive data and session statistics. phase4/customers.py uses the Phase 1 feature builder and selected bundles. Historical results and two scoring cutoffs are cached in memory. Restart the dashboard after replacing the archive or models.
- phase4/static contains the dashboard and local chart code. phase4/screenshots contains actual Edge inspection captures.
- The demo store contains local test activity. Its small counts do not generalize to the archive. Visitor IDs belong to separate populations. No example visitors, predictions or experimental results are injected by the dashboard.
- This is a local single-user development server with no dashboard authentication. Keep it on loopback. Customer data and CSV files should remain private. The live data adapter reads the full demo log and the decision history for the selected dates. A larger deployment needs pagination, access controls and incremental aggregation. Phase 5 and causal effect estimation are outside this implementation.

## Verification

```powershell
python -m unittest discover -s tests -v
```

All 18 tests passed, including five dashboard tests in tests/test_phase4.py. They cover archived counts, missing SQLite data, session boundaries, ordered funnel events, multi-item orders, model outputs and SHAP reconstruction, database immutability, feedback and both experiment arms. Test fixtures run in temporary databases. Edge inspection covered the five desktop and mobile views, source and date switching, customer search, score segments, model and matrix selection, two CSV downloads, empty ranges and automatic refresh.

The default historical period returned 299,363 active visitors, 354,064 sessions, 3,448 distinct orders and 0.792% visitor conversion. Its 4,407 transaction lines are consistent with orders containing multiple items.

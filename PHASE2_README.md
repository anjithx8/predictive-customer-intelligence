# Phase 2 • Mono Supply

From the project root, using the Phase 1 Python environment with Flask installed, run

```powershell
python -m phase2.app
```

Open [the local shop](http://127.0.0.1:5050/). Stop with Ctrl+C. Run all tests with `python -m unittest discover -s tests -v`. The shop requires the selected run01 bundles. No external assets, payments or training jobs are needed.

1. Open a product. The first view starts scoring. The catalog and filters do not count as views.
2. Add an item using the detail page or + button. The bag persists across refreshes. Remove deletes the whole line without inventing a RetailRocket event.
3. Complete a simulated order. Each distinct product generates one transaction row sharing the order ID. Repeated additions generate separate cart events. No money changes hands.
4. Open How it works for scores and thresholds. New visitor switches the browser to a fresh cookie and bag. Previous records persist.

## Data contract

GET /api/store returns products, numeric visitor ID, cart, features, scores and optional order ID. POST to that path with JSON and the X-Store header set to demo. Send an action of view, addtocart or remove with an integer item from 1 through 8, or checkout or restart without an item. The server assigns the timestamp, visitor and order identifiers. The random HttpOnly visitor cookie lasts 30 days. SQLite data lives in phase2/local/store.sqlite3. The events table contains id, timestamp (UTC epoch milliseconds), visitorid, event, itemid and transactionid. Visitor 1 in the initial workspace database is a browser smoke test. Keep demo events separate from training and any real customer data.

The server reuses phase1.audit.history_features with a cutoff one millisecond after the current timestamp so the triggering event enters the half-open history window. Model scores refresh on API requests. The trained classifier expects 30 days of history and starts a new session after more than 30 minutes of inactivity. It returns no predictions for an empty history. Scores need not change after every event. See [Phase 1](PHASE1_README.md) for the precise feature and label definitions.

This is a single-user localhost demo using the Flask development server. The catalog and rupee prices are fictional. Weekly historical snapshots differ from live sessions with near-zero recency. Scores are uncalibrated and live accuracy has not been measured. The database retains old rows even after they leave the feature window. No intervention engine or analytics dashboard is included.

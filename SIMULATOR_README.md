# Strata customer simulator

[Desktop preview](simulator/desktop.png) · [Mobile preview](simulator/mobile.png)

## Run locally

Use the same Python 3.12 environment and run01 bundles as Strata. No new dependencies are required. From the project root, stop any older dashboard process with Ctrl+C and launch one dashboard instance.

```powershell
python -m phase4.app
```

1. Open [Strata](http://127.0.0.1:5051/) and choose **Simulator**. Refresh an older browser tab if needed.
2. Choose 1–100 bots. Try seven bots, Mixed behaviours and Normal to see all profiles. Start creates a fresh set of visitors. Controls lock the settings during the run.
3. Watch the log refresh every two seconds. Click a visitor to see the 12 rolling features, model scores, timeline and TreeSHAP contributions. Select **Simulated · Bots** in Overview, Customers, Action centre and Funnel. These reports use their own UTC date filter and refresh every 15 seconds. Models stays on the fixed RetailRocket evaluation.
4. **Pause** waits for the current API request to finish. **Resume** continues with the same cookies, carts and pending steps. Wall time continues during a pause. **Stop** joins the scheduler and keeps recorded data. Closing a browser tab does not stop a run. Stop before leaving, or use Ctrl+C in the dashboard terminal.
5. **Reset simulation data** requires confirmation. It stops the local worker and clears simulated records across all runs. Sequence counters are retained to avoid reusing visitor IDs. There is no undo.

The interactive store can run independently with `python -m phase2.app` on port 5050. The simulator does not need that server online. It dispatches requests to the same Flask application in process. Historical data is only needed for RetailRocket reports.

## Behaviour and timing

| Profile | Behaviour |
|---|---|
| Window shopper | Looks at several products, then browses again. |
| Interested shopper | Compares related products, considers a cart addition, then may check out or remove the item. |
| Impulsive buyer | Views, adds and purchases with short delays. |
| Cart abandoner | Leaves an item in the bag for 31–40 minutes, checks the decision, then removes it. |
| Loyal customer | Favours repeat items and can purchase several products together. |
| Inactive customer | Views one product, then waits one to two hours between visits. |
| Random shopper | Varies products, cart activity and checkout. |

Mixed runs cycle through the table in order and shuffle the resulting roster. Groups smaller than seven cover the first N profiles. Each bot uses a separate random stream. Base delays in simulator/behaviour.py are 8, 2.5 and 0.45 seconds for slow, normal and fast. Individual actions use jitter and profile multipliers. Abandonment and inactivity use real elapsed time at all speeds. No event times are backdated. A quick demonstration will not exercise a 30-minute idle rule or a full retention window.

## Architecture and controls

- **simulator/runner.py** interleaves independent bot generators using a due-time heap, a condition variable and a single worker thread. At most one store operation runs at once, followed by at least 100 ms of quiet time. Higher counts share this budget. The active count includes scheduled bots waiting between requests. Paused and stopped runs show zero active bots.
- **simulator/storage.py** registers an opaque visitor token and profile per bot. IDs start at 2,000,000,001. Each Flask client has its own cookie jar. The bot store uses SQLite WAL, a separate SQLite transaction as an exclusive process lease and the store's existing immediate write transactions. Pause, stop and reset synchronize with in-flight writes. A second controller cannot start or reset while the owning process holds the lease.
- **Store integration** uses POST /api/store for view, addtocart, remove and checkout. GET /api/store refreshes eligibility without inventing events. The existing backend handles the 30-minute session split, rolling features, saved XGBoost thresholds and Phase 3 rules. A checkout records one transaction line per distinct cart product. Removal and reassessment do not count as clickstream events. A decision can cover multiple transaction lines. No exposures, customer responses or model scores are fabricated.
- **Strata** uses the existing scoring and explanation code for simulated profiles. TreeSHAP is computed on demand. The simulator log shows the most recent 60 committed events and can be exported to CSV. Total events and distinct orders accumulate since reset, independent of the report dates. The fourth card counts distinct visitors in that log.
- **simulator/api.py** provides GET /api/simulator for status and POST on the same route with JSON and the header X-Strata set to simulator. Commands are start, pause, resume, stop and reset. Reset requires confirm set to true. Example start payload follows.

```json
{"command":"start","count":7,"speed":"normal","kind":"mixed"}
```

The other kind values are window, interested, impulsive, abandoner, loyal, inactive and random. Invalid inputs return 400. Conflicting commands return 409. Run one local dashboard server with no reloader. The owner handles controls and thread shutdown. Restarting the server preserves committed data but does not resume bot generators.

## Data separation

| Source | Location |
|---|---|
| Simulated · Bots | phase2/local/store.sqlite3.bots.sqlite3 |
| Simulator process lease | phase2/local/store.sqlite3.bots.lease.sqlite3 |
| Live demo · Store | phase2/local/store.sqlite3 |
| RetailRocket · Historical | data/raw/events.csv |

Reset accepts no path or visitor parameters. It checks the dedicated file, application marker, bot registry and visitor membership before deleting rows in one transaction. It refuses an unmarked database or an alias to the store. No live or historical table is a reset target. The live source includes pre-existing demo and manual test traffic. These local stores are unsuitable for measuring real business impact. Scores are uncalibrated. The simulator does not estimate uplift or retrain models.

## Verification

```powershell
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s tests -p test_simulator.py -v
```

The full suite passed 23 tests in 57.028 seconds on the development machine, including all 18 earlier tests. The ramp used temporary databases, mixed profiles, fast mode and seed 42. Each run waited for all visitors and the designated repeat and impulse buyers to generate events and orders, then paused, resumed, stopped, verified and reset. Timings include checks through decision retrieval. They are observations, not throughput guarantees.

| Bots | Views | Cart adds | Transaction lines | Total events | Orders | Decisions | Seconds |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 12 | 5 | 3 | 20 | 2 | 19 | 4.89 |
| 20 | 43 | 12 | 6 | 61 | 6 | 61 | 11.70 |
| 50 | 121 | 35 | 20 | 176 | 16 | 176 | 30.94 |

Tests checked visitor uniqueness, SQLite integrity, dashboard totals, feature updates, three prediction scores reconstructed from TreeSHAP margins, explained decisions, paused event stability, shutdown, invalid inputs, duplicate ownership, foreign-file rejection and byte-for-byte preservation of the live database. Headless Edge checks exercised desktop and phone layouts, controls, simulated customer links, the action centre and reset.

The 100-bot input limit was not load-tested. Long idle waits were checked in generator tests without waiting hours. CPU and memory use were bounded by design, not benchmarked. Large histories can slow full-log dashboard queries. Reset between demonstrations when prior simulated activity is no longer needed.

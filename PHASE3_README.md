# Phase 3 decision engine

Run from the project root with the existing Flask and Phase 1 environment.

```powershell
python -m phase2.app
python -m unittest discover -s tests -v
```

Run tests in a second terminal. They use temporary databases. The first command starts the localhost demo on port 5050 and adds tables to phase2/local/store.sqlite3 without rewriting previous events. The storefront works unchanged. It does not display interventions or report customer responses automatically. The API is the integration point for a future delivery client.

## Decision flow

The Phase 2 service loads the run01 predictor, builds rolling 30-day features, and sends the three score/threshold pairs to phase3/engine.py via phase3/tracking.py. The engine is independent of Flask, pandas and the storefront. Scores are uncalibrated. Each comparison uses >= with the matching validated threshold from the saved bundle. Policy settings cannot override the model thresholds.

Edit phase3/policy.json and restart. Change version when changing policy. The settings are demo assumptions, not empirically optimized. A latest purchase blocks all prompts until a new tracked event. With fewer than three events or missing scores, collect_history waits for ordinary usage. Otherwise the first matching rule in priority wins.

| Default order | Condition and intent |
|---|---|
| avoid_discount | Conversion meets threshold. Keep normal pricing. Internal guidance only. |
| cart_reminder | Nonempty cart and at least 30 minutes without a tracked event or item removal. |
| checkout_assistance | Intent meets threshold, conversion falls below it, and cart is nonempty. |
| recommend_products | Same model conditions with empty cart. Suggest unseen items in the latest viewed category. |
| retention | Churn meets threshold after at least 24 hours of inactivity. |
| no_action | No match or suppression. |

The action list must contain every ranked rule exactly once. A contact cooldown of 24 hours and a rolling limit of three exposures per seven days apply across actions. The caps count shown events. Unchanged requests reuse the same recommendation for up to 15 minutes, retaining the original score snapshot. New events, changed cart or rule outcomes may supersede it. The caller must report actual exposure and deduplicate by decision ID. Eligibility is recomputed on requests only. There is no background timer, outbound messaging, payment or discount application. A reminder requires evaluation after the idle interval and before a new tracked event. History older than the feature window no longer supplies eligibility.

## HTTP integration

Use the same cookie session throughout. No visitor ID parameter is accepted. Requests to /api/store now include a recommendation field. Reading the current recommendation may create a visitor and log a decision. History reads do not create decisions.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/recommendations | Current decision, explanation, priority-ordered matches, product_ids, contact flag, scores, thresholds, context and expiration |
| GET | /api/recommendations/history | Latest 50 decisions with feedback timestamps. Append ?before=ID for older rows using the last returned ID. |
| POST | /api/recommendations/ID/feedback | JSON with kind set to shown, accepted or dismissed. Requires X-Store header set to demo. |

For example, run this from the browser console on the local store.

```js
const current = await (await fetch('/api/recommendations')).json()
console.log(current.action, current.explanation, current.contact)
const historyPage = await (await fetch('/api/recommendations/history')).json()

async function feedback(id, kind) {
  const result = await fetch('/api/recommendations/' + id + '/feedback', {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Store': 'demo'},
    body: JSON.stringify({kind})
  })
  if (!result.ok) throw Error((await result.json()).error)
  return result.json()
}
```

Only present a current unexpired decision with contact true. Report shown after actual display, then accepted or dismissed only on an explicit response. An exposure must reference the latest active decision. A later response may refer to a previously shown decision. A repeated identical report returns the original timestamp (200). New records return 201. Invalid requests return 400, a missing session 401, a foreign or missing decision 404, and incompatible transitions 409. Feedback is self-reported by the client. Local cookies and demo headers are not production authentication.

## Evidence and experiments

All timestamps are server UTC epoch milliseconds. Inside the same SQLite write transaction as the store request, nba_decisions captures the visitor, event watermark, features, score and threshold snapshot, cart, configuration, matched rules, proposed action, final decision and assignment. nba_cart_activity records removals separately to preserve the RetailRocket event schema. nba_feedback stores exposure and response timestamps separately. nba_assignments stores one visitor assignment per experiment.

The default experiment value is null. For an explicitly planned local trial, set it to `{"id":"pilot-01","holdout_percent":20}` and use a fresh ID whenever the design changes. Eligible visitors are randomized once with the configured holdout percentage. The control arm retains the proposed action for audit but receives no_action and contact false. Only the treatment arm is eligible for display. Assignment alone never records exposure. Visitor resets create new identities. A decision can be logged without any delivery.

For future evaluation, define the outcome, eligibility criteria and follow-up window before enrollment. Use the first eligible assignment per visitor, retain both arms, and join events on visitorid strictly after the decision watermark within the follow-up period. Count distinct transaction IDs for orders. Exclude incomplete follow-up windows consistently. Use assignment for intention-to-treat comparisons. Do not equate acceptance with purchase, treat unexposed sessions as randomized controls, or infer incremental sales from these demo logs. No experiment was enabled, no uplift model was trained and no causal effect was measured.

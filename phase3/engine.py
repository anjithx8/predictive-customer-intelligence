"""Pure rules. No storage, ML loading, or web dependencies."""
import json
from pathlib import Path

MINUTE = 60000
WEEK = 7 * 24 * 60 * MINUTE
CONTACT = {"cart_reminder", "checkout_assistance", "recommend_products", "retention"}


def policy(path=None):
    cfg = json.loads(Path(path or Path(__file__).with_name("policy.json")).read_text())
    order = cfg["priority"]
    if len(order) != len(set(order)) or set(order) != CONTACT | {"avoid_discount"}:
        raise ValueError("Each priority must appear exactly once")
    for key in ("min_events", "cart_idle_minutes", "retention_idle_minutes",
                "cooldown_minutes", "weekly_limit", "valid_minutes"):
        if type(cfg[key]) is not int or cfg[key] < 1:
            raise ValueError(key)
    exp = cfg["experiment"]
    if exp is not None and (not isinstance(exp, dict) or not isinstance(exp.get("id"), str)
                            or not exp["id"].strip() or type(exp.get("holdout_percent")) is not int
                            or not 0 < exp["holdout_percent"] < 100):
        raise ValueError("Invalid experiment")
    return cfg


def decide(cfg, features, scores, cart, related, purchased, idle_ms, exposure_ages):
    def result(action, explanation, matches=()):
        return dict(action=action, explanation=explanation, matches=list(matches),
                    product_ids=related if action == "recommend_products" else [],
                    contact=action in CONTACT)

    if purchased:
        return result("no_action", "The latest event is a purchase. Skip further prompts.")
    if features.get("total_events", 0) < cfg["min_events"] or not scores:
        return result("collect_history", f"Wait for at least {cfg['min_events']} events and model scores.")
    high = {k: v["score"] >= v["threshold"] for k,v in scores.items()}
    intent = high["purchase_intent"]
    conversion = high["conversion"]
    rules = {}
    if conversion:
        rules["avoid_discount"] = "Conversion score meets its threshold. Keep the regular price."
    if cart and idle_ms >= cfg["cart_idle_minutes"] * MINUTE:
        rules["cart_reminder"] = f"The bag still contains items after {idle_ms//MINUTE} minutes of inactivity."
    if intent and not conversion:
        if cart:
            rules["checkout_assistance"] = "Intent meets its threshold, conversion is below threshold and the bag is open. Offer checkout help."
        elif related:
            rules["recommend_products"] = "Intent meets its threshold. Suggest unseen alternatives in the most recently viewed category."
    if high["churn"] and idle_ms >= cfg["retention_idle_minutes"] * MINUTE:
        rules["retention"] = "Churn score meets its threshold after extended inactivity. Offer a check-in."
    matches = [name for name in cfg["priority"] if name in rules]
    if not matches:
        return result("no_action", "No intervention rule matched this activity and score combination.")
    winner = matches[0]
    if winner in CONTACT:
        if any(age < cfg["cooldown_minutes"] * MINUTE for age in exposure_ages):
            return result("no_action", "A recent exposure is still within the contact cooldown.", matches)
        if sum(age < WEEK for age in exposure_ages) >= cfg["weekly_limit"]:
            return result("no_action", "The rolling seven-day exposure limit was reached.", matches)
    return result(winner, rules[winner], matches)

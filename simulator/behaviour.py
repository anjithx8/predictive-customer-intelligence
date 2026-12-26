"""Each generator describes one independent, recurring shopping journey."""
from random import Random
from phase2.app import PRODUCTS

TYPES = {
    "window": "Window shopper",
    "interested": "Interested shopper",
    "impulsive": "Impulsive buyer",
    "abandoner": "Cart abandoner",
    "loyal": "Loyal customer",
    "inactive": "Inactive customer",
    "random": "Random shopper",
}
SPEEDS = {"slow": 8.0, "normal": 2.5, "fast": 0.45}


def journey(kind, rng: Random, seconds):
    """Yield API action, product and wait in seconds after that action."""
    catalog = list(range(1, len(PRODUCTS)+1))
    favorite = rng.choice(catalog)

    def delay():
        return rng.uniform(.6, 1.6) * seconds

    while True:
        item = favorite if kind == "loyal" and rng.random() < .8 else rng.choice(catalog)
        related = [i for i in catalog if i != item and PRODUCTS[i-1][1] == PRODUCTS[item-1][1]]
        other = rng.choice(related or catalog)
        yield "view", item, delay()
        if kind == "window":
            for pick in rng.sample(catalog, rng.randint(2,5)):
                yield "view", pick, delay()*1.5
        elif kind == "interested":
            yield "view", other, delay()
            yield "view", item, delay()
            if rng.random() < .8:
                yield "addtocart", item, delay()*2
                if rng.random() < .4:
                    yield "checkout", None, delay()
                else:
                    yield "remove", item, delay()
        elif kind == "impulsive":
            yield "addtocart", item, delay()*.5
            yield "checkout", None, delay()
        elif kind == "abandoner":
            yield "view", item, delay()
            yield "addtocart", item, rng.uniform(1860,2400)
            yield "reassess", None, delay()*3
            yield "remove", item, delay()
        elif kind == "loyal":
            yield "view", other, delay()
            yield "addtocart", item, delay()
            if rng.random() < .42:
                yield "addtocart", other, delay()
            yield "checkout", None, delay()*4
        elif kind == "inactive":
            # Preserve wall-clock recency. Never backdate a model input.
            yield "reassess", None, rng.uniform(3600,7200)
            continue
        else:
            for pick in rng.sample(catalog,rng.randint(1,3)):
                yield "view", pick, delay()
            if rng.random() < .55:
                yield "addtocart", pick, delay()
                if rng.random() < .5:
                    yield "checkout", None, delay()
                else:
                    yield "remove", pick, delay()
        yield "reassess", None, delay()*rng.uniform(2,6)

"""Offline evaluation and constrained model rollout. No raw profile or voice input."""

from collections import Counter, defaultdict
from functools import lru_cache
from math import ceil
from statistics import mean, median
from uuid import uuid4

from psycopg.types.json import Jsonb

from .db import connect, policy, tx
from .ranking import DEFAULT, FACTORS, score


def summary(rows):
    def rate(key):
        flags = [int(r[key]) for r in rows if r[key] is not None]
        return mean(flags) if flags else None

    waits = sorted(r["waited"] for r in rows)
    connected = [r for r in rows if r["connected"]]
    return dict(
        offers=len(rows),
        acceptance=rate("accepted"),
        connections=rate("connected"),
        median=median(waits) if waits else None,
        p95=waits[ceil(len(waits) * 0.95) - 1] if waits else None,
        positive=rate("positive"),
        responses=sum(r["positive"] is not None for r in rows),
        repeat=mean(int(r["repeated"]) for r in connected) if connected else None,
        skips=rate("skipped"),
        blocks=rate("blocked"),
        reports=rate("reported"),
        harm=mean(int(r["blocked"] or r["reported"]) for r in rows) if rows else None,
    )


def metrics(rows):
    def split(key):
        grouped = defaultdict(list)
        for row in rows:
            grouped[row[key]].append(row)
        return {str(k): summary(v) for k, v in grouped.items()}

    langs = split("lang")
    rates = [s["acceptance"] for s in langs.values() if s["offers"] >= 30]
    return dict(
        overall=summary(rows),
        languages=langs,
        arms=split("arm"),
        acceptance_gap=max(rates) - min(rates) if len(rates) > 1 else None,
    )


def label(r):
    if r["blocked"] or r["reported"] or r["skipped"] or not r["accepted"]:
        return 0
    if not r["connected"] or r["positive"] is False or (r["rating"] or 3) < 3:
        return 1
    return 3 if r["positive"] or (r["rating"] or 0) >= 4 else 2


def vector(row):
    return [row[k] for k in FACTORS]


def grouped(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["actor"]].append(r)
    return [g for g in groups.values() if len({label(r) for r in g}) > 1]


def fit(rows, weights=DEFAULT):
    # Temporal holdout, entire sessions on one side of the split.
    sessions = {r["session_id"] for r in rows}
    if len(sessions) < 1000 or len({r["actor"] for r in rows}) < 200:
        raise ValueError("Need 1,000 ended sessions and 200 distinct consenting participants")
    cutoff = sorted(r["created"] for r in rows)[int(len(rows) * 0.8)]
    train = grouped([r for r in rows if r["created"] < cutoff])
    test = grouped([r for r in rows if r["created"] >= cutoff])
    if len(train) < 100 or len(test) < 30:
        raise ValueError("Too few participants with contrasting outcomes in both periods")
    langs = set(r["lang"] for r in rows)
    for groups, limit in [(train, 50), (test, 15)]:
        totals = Counter(r["lang"] for g in groups for r in g)
        if any(totals[lang] < limit for lang in langs):
            raise ValueError("Insufficient language coverage across training and holdout")
        if max(map(len, groups)) > sum(map(len, groups)) * 0.05:
            raise ValueError("A single participant dominates the sample")
    import lightgbm as lgb
    import numpy as np
    from sklearn.metrics import ndcg_score

    data = [r for g in train for r in g]
    params = dict(
        objective="lambdarank", verbosity=-1, seed=42, num_threads=2, num_leaves=12, learning_rate=0.05
    )
    model = lgb.train(
        params,
        lgb.Dataset(
            np.array([vector(r["features"]) for r in data]),
            label=[label(r) for r in data],
            group=list(map(len, train)),
            feature_name=list(FACTORS),
        ),
        num_boost_round=60,
    )
    held = [r for g in test for r in g]
    predictions = model.predict(np.array([vector(r["features"]) for r in held]), num_threads=2)
    baseline, trial = [], []
    start = 0
    for g in test:
        relevance = [[label(r) for r in g]]
        baseline.append(float(ndcg_score(relevance, [[score(r["features"], weights) for r in g]], k=5)))
        trial.append(float(ndcg_score(relevance, [predictions[start : start + len(g)]], k=5)))
        start += len(g)
    return model.model_to_string(), dict(
        weighted_ndcg5=mean(baseline),
        model_ndcg5=mean(trial),
        weights=weights,
        training_rows=len(data),
        validation_rows=len(held),
        groups=len(test),
        languages=sorted(langs),
    )


def cohort(db, cutoff):
    return db.execute(
        """SELECT o.* FROM observations o JOIN sessions s ON s.id=o.session_id
        WHERE s.ended < %s ORDER BY o.created,o.session_id,o.actor""",
        (cutoff,),
    ).fetchall()


def train():
    with connect() as db:
        cutoff = db.execute("SELECT extract(epoch FROM now())-86400 AS t").fetchone()["t"]
        rows = cohort(db, cutoff)
        weights = policy(db).weights
        rev = db.execute("SELECT count(*) n FROM changes").fetchone()["n"]
    artifact, results = fit(rows, weights)
    with tx() as db:
        if rev != db.execute("SELECT count(*) n FROM changes").fetchone()["n"] or rows != cohort(
            db, cutoff
        ):
            raise ValueError("Consent, outcomes or configuration changed during training. Retry.")
        mid = uuid4()
        db.execute(
            "INSERT INTO models(id,artifact,results) VALUES(%s,%s,%s)", (mid, artifact, Jsonb(results))
        )
        db.execute(
            "INSERT INTO contributors SELECT %s,unnest(%s::uuid[])",
            (mid, list({r["actor"] for r in rows})),
        )
    return results


@lru_cache(maxsize=2)
def predictor(model_id, artifact):
    import lightgbm as lgb

    return lgb.Booster(model_str=artifact)


def rerank(db, model_id, features, languages):
    import numpy as np

    record = db.execute("SELECT artifact,results FROM models WHERE id=%s", (model_id,)).fetchone()
    if not record:
        raise ValueError("Model has been retired")
    if languages - set(record["results"]["languages"]):
        raise ValueError("No evaluation data for this language")
    scores = predictor(model_id, record["artifact"]).predict(
        np.array([vector(x) for x in features]), num_threads=1
    )
    if not np.all(np.isfinite(scores)):
        raise ValueError("Invalid model predictions")
    return scores


if __name__ == "__main__":
    print(train())

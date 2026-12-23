"""Repeatable synthetic arrivals. No database, live profiles or voice data."""

import random

from match.learning import metrics
from match.ranking import DEFAULT, Profile, compatible, factors, score


def simulate(seed=721, count=600):
    rng = random.Random(seed)
    tags = "music football drawing cooking movies esports books travel dance yoga".split()
    people = {}
    for i in range(count):
        lang = rng.choices(["en", "hi", "es", "ta", "fr"], weights=[45, 25, 15, 10, 5])[0]
        langs = [lang] + (["en"] if lang != "en" and rng.random() < 0.45 else [])
        people[i] = Profile(
            name=f"Guest {i}",
            birthday=f"{rng.randrange(1968, 2005)}-02-10",
            languages=langs,
            required=lang if rng.random() < 0.6 else "",
            interests=rng.sample(tags, rng.randrange(0, 6)),
            preferred=rng.sample(tags, rng.choice([0, 0, 1, 2])),
            maximum=rng.choice([40, 75, 110]),
            allow_relax=rng.random() < 0.7,
        )
    ineligible = set(rng.sample(list(people), 30))
    blocked = {tuple(sorted(rng.sample(list(people), 2))) for _ in range(3000)}
    queue = {}
    paired = set()
    abandoned = 0
    rows = []
    t = 0
    for i in people:
        t += rng.expovariate(0.7)
        for old in list(queue):
            if t - queue[old] > 150:
                queue.pop(old)
                abandoned += 1
        if i in ineligible:
            continue
        queue[i] = t
        for first in list(queue):
            if first not in queue:
                continue
            options = []
            for second, entered in queue.items():
                if first == second or tuple(sorted((first, second))) in blocked:
                    continue
                a, b = people[first], people[second]
                lang = compatible(a, b, t - queue[first], t - entered)
                if lang:
                    f = factors(a, b, lang, None, wait=t - entered)
                    options.append((score(f, DEFAULT), second, lang))
            if not options:
                continue
            _, second, lang = max(options)
            assert not paired.intersection([first, second])
            assert not ineligible.intersection([first, second])
            assert tuple(sorted((first, second))) not in blocked
            assert lang in set(people[first].languages) & set(people[second].languages)
            paired.update([first, second])
            accepted = rng.random() < 0.73
            connected = accepted and rng.random() < 0.95
            for actor in (first, second):
                rows.append(
                    dict(
                        lang=lang,
                        arm="weighted",
                        accepted=accepted,
                        connected=connected,
                        waited=t - queue.pop(actor),
                        positive=rng.random() < 0.7 if connected else None,
                        repeated=False,
                        blocked=rng.random() < 0.03,
                        reported=rng.random() < 0.01,
                        skipped=not accepted,
                    )
                )
    assert len(rows) + len(ineligible) + len(queue) + abandoned == count
    return dict(
        arrivals=count,
        excluded=len(ineligible),
        pairs=len(paired) // 2,
        abandoned=abandoned,
        pending=len(queue),
        synthetic=metrics(rows),
    )


if __name__ == "__main__":
    print(simulate())

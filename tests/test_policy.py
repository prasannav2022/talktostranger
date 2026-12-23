import pytest
from match.embedding import embed
from match.learning import fit, metrics
from match.ranking import DEFAULT, Profile, Settings, compatible, factors, score
from pydantic import ValidationError


def profile(**kwargs):
    return Profile(
        **dict(
            dict(
                name="Sam", birthday="1998-08-23", languages=["en", "hi"], interests=["Chess", "music"]
            ),
            **kwargs,
        )
    )


def test_cold_start_and_normalization():
    a = profile()
    b = profile(languages=["hi", "en"], interests=["chess"])
    f = factors(a, b, "en", 0.8, wait=900)
    assert f == dict(
        interests=0.5, language=0.75, semantic=0.5, preferences=1, reputation=0.5, waiting=1
    )
    assert score(f, DEFAULT) == pytest.approx(0.675)
    assert embed(a) is None
    for x in (-100, 100):
        f = factors(profile(semantic_consent=True), profile(semantic_consent=True), "hi", x, x, 3, x)
        assert all(0 <= v <= 1 for v in f.values())
    assert factors(a, b, "hi", None, 5, 1)["reputation"] == pytest.approx(7 / 12)


def test_weights():
    for changes in ({"language": -1}, {"language": float("nan")}, {"unknown": 0}, {"language": 1}):
        with pytest.raises(ValidationError):
            Settings(weights=DEFAULT | changes)


@pytest.mark.parametrize(
    "field,value",
    [
        ("birthday", "2016-10-14"),
        ("minimum", 15),
        ("required", "ja"),
        ("languages", ["xx"]),
        ("maximum", 120),
        ("admin", True),
    ],
)
def test_reject_invalid(field, value):
    with pytest.raises(ValidationError):
        profile(**{field: value})


def test_mandatory_and_opt_in():
    a = profile(preferred=["chess", "cinema"], allow_relax=True)
    assert not compatible(a, profile(), 29, 100)
    assert compatible(a, profile(), 30, 0)
    b = profile(interests=[])
    assert not compatible(a, b, 89, 0)
    assert compatible(a, b, 90, 0)
    assert not compatible(b, profile(preferred=["chess"]), 500, 500)
    assert not compatible(profile(required="hi"), profile(required="en"), 500, 500)
    for other in [
        profile(countries=["IN"]),
        profile(genders=["woman"]),
        profile(minimum=90),
        profile(languages=["ja"]),
    ]:
        assert not compatible(a, other, 500, 500)
        assert not compatible(other, a, 500, 500)


def test_measurement():
    assert metrics([])["overall"]["acceptance"] is None
    rows = [
        dict(
            waited=i,
            accepted=i < 30,
            arm="weighted",
            lang="en" if i < 30 else "hi",
            connected=True,
            repeated=False,
            positive=None,
            skipped=False,
            blocked=i == 0,
            reported=i == 0,
        )
        for i in range(60)
    ]
    m = metrics(rows)
    assert m["overall"]["p95"] == 56 and m["overall"]["median"] == 29.5
    assert m["overall"]["harm"] == 1 / 60 and m["acceptance_gap"] == 1
    with pytest.raises(ValueError):
        fit([])


def test_offline_ranking_pipeline():
    rows = []
    for i in range(2400):
        good = i // 200 % 2 == 1
        rows.append(
            dict(
                session_id=i,
                actor=i % 200,
                created=i,
                features=DEFAULT | {"language": float(good)},
                accepted=good,
                connected=good,
                reported=False,
                blocked=False,
                skipped=False,
                rating=None,
                positive=good,
                lang=["hi", "en"][i % 2],
            )
        )
    artifact, report = fit(rows)
    assert artifact and report["validation_rows"] > 0
    assert 0 <= report["model_ndcg5"] <= 1 and 0 <= report["weighted_ndcg5"] <= 1

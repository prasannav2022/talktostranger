from simulate import simulate


def test_multilingual_simulation():
    sample = simulate()
    assert sample["pairs"] > 0
    assert len(sample["synthetic"]["languages"]) == 5
    assert sample["abandoned"] > 0
    assert sample["synthetic"]["overall"]["p95"] <= 150

from scripts.improve_loop import should_stop


def test_should_stop_when_target_is_beaten():
    baseline = {"simple9": 0.09}
    history = [{"simple9": 0.46, "iteration": 1}]
    assert should_stop(history, baseline, patience=2) is True


def test_should_stop_after_plateau():
    baseline = {"simple9": 0.09}
    history = [
        {"simple9": 0.20, "iteration": 1},
        {"simple9": 0.201, "iteration": 2},
        {"simple9": 0.202, "iteration": 3},
    ]
    assert should_stop(history, baseline, patience=2) is True


def test_should_keep_going_below_target_with_gains():
    baseline = {"simple9": 0.09}
    history = [
        {"simple9": 0.10, "iteration": 1},
        {"simple9": 0.20, "iteration": 2},
    ]
    assert should_stop(history, baseline, patience=2) is False

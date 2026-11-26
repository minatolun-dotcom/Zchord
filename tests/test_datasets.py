"""Dataset registry: license facts gate commercial use from primary sources."""

from server.datasets import DATASETS, DatasetSpec, commercial_use_allowed


def test_commercial_use_rejected_for_nc_sa():
    assert commercial_use_allowed("casd") is False
    assert commercial_use_allowed("choco_casd") is False
    assert commercial_use_allowed("guitarset") is True
    assert commercial_use_allowed("isophonics") is False


def test_registry_entries_are_exact():
    expected = {
        "guitarset": ("CC BY 4.0", True, True),
        "billboard": ("CC0", True, False),
        "choco": ("CC BY 4.0", True, False),
        "casd": ("CC BY-NC-SA 4.0", False, False),
        "choco_casd": ("CC BY-NC-SA 4.0", False, False),
        "choco_jaah": ("CC BY-NC-SA 4.0", False, False),
        "choco_mozart": ("CC BY-NC-SA 4.0", False, False),
        "isophonics": ("unresolved", False, False),
    }
    assert set(DATASETS) == set(expected)
    for name, (license_name, commercial, audio) in expected.items():
        spec = DATASETS[name]
        assert isinstance(spec, DatasetSpec)
        assert (spec.license, spec.commercial_ok, spec.audio_available) == (
            license_name,
            commercial,
            audio,
        )


def test_unknown_dataset_is_not_commercially_allowed():
    assert commercial_use_allowed("not-a-dataset") is False

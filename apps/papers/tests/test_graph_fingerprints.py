from apps.papers.tests.graph_fingerprints import fingerprints
from apps.papers.tests.graph_pins import PINS


def test_every_registered_graph_form_is_byte_identical_to_main():
    """إضافة المنطقة والمحور لا تغيّر `as_dict` لأي رسم قائم: البصمات قيست قبل أي تعديل في graphs.py."""
    found = fingerprints()
    assert found.keys() == PINS.keys()
    assert {k: v for k, v in found.items() if v != PINS[k]} == {}

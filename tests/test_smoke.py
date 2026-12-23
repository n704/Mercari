"""Keeps the verify pipeline meaningful until Phase 1 adds real tests."""

import mercari_shopper


def test_package_imports() -> None:
    assert mercari_shopper.__doc__

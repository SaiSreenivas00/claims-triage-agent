from triage.redact import redact


def test_removes_contact_and_card_details_but_keeps_dates_and_ids():
    text = ("Email amelia.hart@example.com, phone 07700 900123, postcode LL57 2DG, "
            "card 4111 1111 1111 1111. Claim CLM-1001 on 2026-03-14 for £2,450.00.")
    clean, counts = redact(text)
    assert "example.com" not in clean and "900123" not in clean
    assert "LL57" not in clean and "4111" not in clean
    assert "CLM-1001" in clean and "2026-03-14" in clean and "£2,450.00" in clean
    assert counts == {"EMAIL": 1, "PHONE": 1, "POSTCODE": 1, "CARD_NUMBER": 1}

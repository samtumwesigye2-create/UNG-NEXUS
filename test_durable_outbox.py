import app


def test_outbox_message_state_reads_pulsar_nested_receipt():
    assert app.outbox_message_state({
        "status": "accepted",
        "result": {"accepted": True, "status": "queued"}
    }) == "queued"


def test_outbox_message_state_distinguishes_relay_acceptance():
    assert app.outbox_message_state({"status": "accepted"}) == "submitted"


def test_outbox_retry_delay_is_exponential_and_bounded():
    assert app.outbox_retry_delay(1) == 1
    assert app.outbox_retry_delay(2) == 2
    assert app.outbox_retry_delay(20) == 300


def test_transport_auth_requires_signed_relay_or_internal_service_token(monkeypatch):
    import lagrange_transport
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_BASE_URL", "")
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_SECRET", "")
    monkeypatch.setattr(app, "PULSAR_BASE_URL", "https://pulsar.example")
    monkeypatch.setattr(app, "INTERNAL_SERVICE_TOKEN", "")
    assert app.pulsar_transport_auth_ready() is False

    monkeypatch.setattr(app, "INTERNAL_SERVICE_TOKEN", "test-token")
    assert app.pulsar_transport_auth_ready() is True

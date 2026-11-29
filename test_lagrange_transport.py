import hashlib
import hmac
import json
import urllib.error

import lagrange_transport
import pulsar_transport


def test_build_request_matches_lagrange_hmac_contract(monkeypatch):
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_SERVICE_NAME", "UNG-NEXUS")
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_KEY_ID", "primary")
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_SECRET", "shared-secret")

    envelope = {
        "message_id": "msg-001",
        "source_system": "UGASHIP",
        "target_system": "UNG-PULSAR",
        "message_type": "shipment.updated",
        "payload": {"shipment_id": "S1"},
    }
    body, headers = lagrange_transport.build_request(
        envelope,
        timestamp="1700000000",
        nonce="nonce-001",
    )

    expected_payload = {
        "from": "UNG-NEXUS",
        "to": "UNG-PULSAR",
        "payload": envelope,
        "idempotency_key": "msg-001",
    }
    assert json.loads(body) == expected_payload
    body_hash = hashlib.sha256(body).hexdigest()
    canonical = "\n".join(("POST", "/v1/relay", "1700000000", "nonce-001", body_hash))
    expected_signature = hmac.new(
        b"shared-secret", canonical.encode(), hashlib.sha256
    ).hexdigest()

    assert headers["X-Lagrange-Service"] == "UNG-NEXUS"
    assert headers["X-Lagrange-Key-ID"] == "primary"
    assert headers["X-Lagrange-Timestamp"] == "1700000000"
    assert headers["X-Lagrange-Nonce"] == "nonce-001"
    assert headers["X-Lagrange-Signature"] == expected_signature


def test_pulsar_transport_prefers_lagrange(monkeypatch):
    envelope = {"message_id": "msg-002", "payload": {"probe": True}}
    expected = (True, 1, 202, None, {"status": "accepted"})
    seen = {}

    def fake_lagrange_relay(value):
        seen["envelope"] = value
        return expected

    monkeypatch.setattr(pulsar_transport, "LAGRANGE_BASE_URL", "https://lagrange.example")
    monkeypatch.setattr(pulsar_transport, "relay_to_lagrange", fake_lagrange_relay)

    result = pulsar_transport.relay(envelope, "Bearer janus-token")

    assert result == expected
    assert seen["envelope"] == envelope


def test_retry_uses_fresh_lagrange_nonce_and_stable_idempotency_key(monkeypatch):
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_BASE_URL", "https://lagrange.example")
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_SERVICE_NAME", "UNG-NEXUS")
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_KEY_ID", "primary")
    monkeypatch.setattr(lagrange_transport, "LAGRANGE_SECRET", "shared-secret")
    monkeypatch.setattr(lagrange_transport, "DELIVERY_RETRIES", 2)
    monkeypatch.setattr(lagrange_transport.time, "sleep", lambda *_: None)

    envelope = {"message_id": "stable-message-001", "payload": {"probe": True}}
    seen = []

    def fake_urlopen(request, timeout):
        seen.append((request.get_header("X-Lagrange-Nonce"), json.loads(request.data.decode())))
        if len(seen) == 1:
            raise urllib.error.HTTPError(request.full_url, 502, "bad gateway", {}, None)
        class Response:
            status = 202
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"status":"queued"}'
        return Response()

    monkeypatch.setattr(lagrange_transport.urllib.request, "urlopen", fake_urlopen)
    result = lagrange_transport.relay(envelope)

    assert result[0] is True
    assert len(seen) == 2
    assert seen[0][0] != seen[1][0]
    assert [item[1]["idempotency_key"] for item in seen] == [
        "stable-message-001", "stable-message-001"
    ]

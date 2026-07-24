"""The A2A/JSON-RPC envelope wrap/unwrap round-trips."""

from agenttrust.protocol import (
    A2A_METHOD,
    ProtocolError,
    payload_of_request,
    payload_of_result,
    wrap_error,
    wrap_request,
    wrap_result,
)


def test_request_roundtrips_the_payload():
    payload = {"type": "task.request", "input": {"provider": "aws"}}
    body = wrap_request(payload)
    assert body["jsonrpc"] == "2.0"
    assert body["method"] == A2A_METHOD
    assert payload_of_request(body) == payload


def test_result_roundtrips_the_payload():
    payload = {"type": "task.offer", "price": 45}
    env = wrap_result(payload, request_id="req-1")
    assert env["id"] == "req-1"
    assert payload_of_result(env) == payload


def test_error_envelope_shape():
    env = wrap_error(-32601, "method not found", "req-9")
    assert env["error"]["code"] == -32601
    assert env["id"] == "req-9"
    assert "result" not in env


def test_missing_data_part_yields_empty_dict():
    assert payload_of_request({"params": {"message": {"parts": []}}}) == {}
    assert payload_of_request({}) == {}


def test_protocol_error_carries_code():
    err = ProtocolError(-32602, "bad params")
    assert err.code == -32602
    assert err.message == "bad params"

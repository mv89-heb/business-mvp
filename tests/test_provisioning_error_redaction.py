"""Regression tests for secret-safe provisioning error persistence."""

from business_app.provisioning.workflow import _redact_error_message


def test_redacts_runtime_secret_values():
    message = "provider rejected request with password=super-secret-value"
    safe = _redact_error_message(message, ["super-secret-value"])
    assert "super-secret-value" not in safe
    assert "[REDACTED]" in safe


def test_redacts_bearer_and_database_connection_strings():
    message = (
        "Authorization: Bearer ghp_exampleSecret123 "
        "connect postgresql://user:pass@host/db?sslmode=require"
    )
    safe = _redact_error_message(message)
    assert "ghp_exampleSecret123" not in safe
    assert "user:pass@host" not in safe
    assert "Bearer [REDACTED]" in safe
    assert "postgresql://[REDACTED]" in safe


def test_redacts_sensitive_query_parameters_and_caps_length():
    message = "https://provider.invalid/callback?access_token=token-value&state=ok " + "x" * 700
    safe = _redact_error_message(message)
    assert "token-value" not in safe
    assert len(safe) <= 500

"""Remote collector transport must be TLS unless explicitly local-only."""

import pytest

from qtrade_data_http.client import CollectorClient, validate_endpoint


def test_plaintext_remote_endpoint_is_rejected():
    with pytest.raises(ValueError):
        validate_endpoint("http://collector.example.com:18100", allow_http=False)
    with pytest.raises(ValueError):
        CollectorClient("http://collector.example.com:18100", "t" * 32)


def test_https_endpoint_accepted_and_local_http_opt_in():
    assert (
        validate_endpoint("https://collector.example.com", allow_http=False)
        == "https://collector.example.com"
    )
    assert validate_endpoint("http://127.0.0.1:18100", allow_http=True) == (
        "http://127.0.0.1:18100"
    )


def test_unknown_scheme_is_rejected():
    with pytest.raises(ValueError):
        validate_endpoint("ftp://collector.example.com", allow_http=True)
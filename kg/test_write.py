import pytest

from kg.write import find_sensitive


@pytest.mark.parametrize("text, name", [
    ("mail a.b@example.org", "email address"),
    ("010-1234-5678", "phone number"),
    ("+82 10 1234 5678", "phone number"),
    ("900101-1234567", "resident registration number"),
    ("4111 1111 1111 1111", "card number"),
    ("AKIA" + "ABCDEFGHIJKLMNOP", "access key"),
    ("ghp_" + "a" * 36, "access key"),
    ("-----BEGIN RSA PRIVATE KEY-----", "private key"),
    ("api_key = abc123", "credential assignment"),
    ("password: hunter2", "credential assignment"),
])
def test_sensitive_found(text, name):
    assert find_sensitive(text) == [name]


@pytest.mark.parametrize("text", [
    "https://medium.com/@author/post",
    "https://doi.org/10.1145/3366423.3380125",
    "2017",
    "arXiv:2402.12345",
    "2026-12-03",
    "ISBN 978-3-16-148410-0",
    "token-level evaluation",
    "pp. 1234-5678",
    "https://ceur-ws.org/Vol-4335/paper3.pdf",
])
def test_sensitive_false_positives(text):
    assert find_sensitive(text) == []

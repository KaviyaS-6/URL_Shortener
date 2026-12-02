from datetime import datetime, timedelta, timezone

import jwt
import pytest

import auth


def test_password_is_hashed():
    password = "StrongPassword123!"
    hashed = auth.hash_password(password)

    assert hashed != password
    assert auth.verify_password(password, hashed)


def test_wrong_password_is_rejected():
    hashed = auth.hash_password("CorrectPassword123!")

    assert not auth.verify_password("WrongPassword123!", hashed)


def test_valid_access_token_returns_user_id():
    token = auth.create_access_token("user-123")

    assert auth.decode_access_token(token) == "user-123"


def test_expired_token_is_rejected():
    payload = {
        "sub": "user-123",
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
    }
    token = jwt.encode(payload, auth.JWT_SECRET_KEY, algorithm=auth.ALGORITHM)

    with pytest.raises(jwt.ExpiredSignatureError):
        auth.decode_access_token(token)


def test_token_without_expiration_is_rejected():
    payload = {"sub": "user-123"}
    token = jwt.encode(payload, auth.JWT_SECRET_KEY, algorithm=auth.ALGORITHM)

    with pytest.raises(jwt.MissingRequiredClaimError):
        auth.decode_access_token(token)


def test_token_without_user_id_is_rejected():
    payload = {
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    token = jwt.encode(payload, auth.JWT_SECRET_KEY, algorithm=auth.ALGORITHM)

    with pytest.raises(jwt.MissingRequiredClaimError):
        auth.decode_access_token(token)


def test_invalid_signature_is_rejected():
    token = jwt.encode(
        {
            "sub": "user-123",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        "incorrect-test-secret-at-least-32-bytes-long",
        algorithm=auth.ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        auth.decode_access_token(token)


def test_protected_endpoint_rejects_missing_token():
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        response = client.post(
            "/shorten",
            json={"long_url": "https://example.com"},
        )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"

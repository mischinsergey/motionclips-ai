"""Регистрация, вход, токены, подтверждение email, закрытие аккаунта."""

from __future__ import annotations

from tests.conftest import auth_headers, register_user


def test_register_creates_user_workspace_and_brand_kit(client):
    data = register_user(client)
    assert data["user"]["email"] == "creator@example.com"
    assert data["tokens"]["access_token"]
    assert data["tokens"]["token_type"] == "bearer"

    headers = auth_headers(data["tokens"])
    workspaces = client.get("/api/v1/workspaces", headers=headers).json()
    assert len(workspaces) == 1
    assert workspaces[0]["owner_user_id"] == data["user"]["id"]

    kits = client.get(
        "/api/v1/brand-kits", params={"workspace_id": workspaces[0]["id"]}, headers=headers
    ).json()
    assert len(kits) == 1
    assert kits[0]["is_default"] is True


def test_register_rejects_duplicate_email(client):
    register_user(client)
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "creator@example.com", "password": "Sup3rSecret!"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


def test_register_validates_password_length(client):
    response = client.post(
        "/api/v1/auth/register", json={"email": "short@example.com", "password": "abc"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_login_and_me(client):
    register_user(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "creator@example.com", "password": "Sup3rSecret!"},
    )
    assert response.status_code == 200
    tokens = response.json()
    me = client.get("/api/v1/auth/me", headers=auth_headers(tokens))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "creator@example.com"
    assert len(me.json()["workspace_ids"]) == 1


def test_login_wrong_password_is_401_with_safe_message(client):
    register_user(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "creator@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_refresh_returns_new_access_token(client):
    data = register_user(client)
    response = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": data["tokens"]["refresh_token"]}
    )
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_access_token_cannot_be_used_as_refresh(client):
    data = register_user(client)
    response = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": data["tokens"]["access_token"]}
    )
    assert response.status_code == 401


def test_protected_endpoint_requires_token(client):
    response = client.get("/api/v1/workspaces")
    assert response.status_code == 401


def test_garbage_token_is_rejected(client):
    response = client.get("/api/v1/workspaces", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_close_account_blocks_access(client):
    data = register_user(client)
    headers = auth_headers(data["tokens"])
    assert client.delete("/api/v1/auth/me", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

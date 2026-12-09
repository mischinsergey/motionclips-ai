"""«Пригласи друга»: код, ссылка и бонус обоим."""

from __future__ import annotations

from app.core.config import settings
from tests.conftest import auth_headers, register_user


def _balance(client, tokens) -> int:
    headers = auth_headers(tokens)
    workspace_id = client.get("/api/v1/workspaces", headers=headers).json()[0]["id"]
    usage = client.get("/api/v1/usage", params={"workspace_id": workspace_id}, headers=headers)
    return usage.json()["balance"]


def test_referral_code_gives_both_users_a_bonus(client):
    inviter = register_user(client, email="inviter@example.com")
    headers = auth_headers(inviter["tokens"])
    summary = client.get("/api/v1/auth/referral", headers=headers).json()
    assert len(summary["code"]) == 8
    assert summary["invited"] == 0
    start = _balance(client, inviter["tokens"])

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "friend@example.com",
            "password": "Sup3rSecret!",
            "referral_code": summary["code"].lower(),
        },
    )
    assert response.status_code == 201, response.text
    friend = response.json()

    bonus = settings.referral_bonus_credits
    assert _balance(client, friend["tokens"]) == settings.credits_default_balance + bonus
    assert _balance(client, inviter["tokens"]) == start + bonus
    after = client.get("/api/v1/auth/referral", headers=headers).json()
    assert after["invited"] == 1
    assert after["credits_earned"] == bonus
    assert after["code"] == summary["code"]


def test_unknown_referral_code_is_ignored(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "solo@example.com", "password": "Sup3rSecret!", "referral_code": "NOPE"},
    )
    assert response.status_code == 201
    assert _balance(client, response.json()["tokens"]) == settings.credits_default_balance

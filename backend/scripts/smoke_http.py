"""Сквозная проверка HTTP-контракта против запущенного сервера.

Использование (сервер уже запущен):
    python scripts/smoke_http.py --base-url http://127.0.0.1:8000

The script registers a dedicated user and walks the Stage 1 path:
health -> register -> workspaces -> brand-kit -> project CRUD -> авторизация.
Внешние платные API не вызываются.
"""

from __future__ import annotations

import argparse
import sys
import uuid

import httpx


def check(condition: bool, message: str) -> None:
    status = "OK  " if condition else "FAIL"
    print(f"[{status}] {message}")
    if not condition:
        raise SystemExit(1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    api = f"{args.base_url.rstrip('/')}/api/v1"
    email = f"smoke-{uuid.uuid4().hex[:10]}@example.com"
    password = "SmokeTest123!"

    with httpx.Client(timeout=30.0) as client:
        health = client.get(f"{api}/health")
        check(health.status_code == 200 and health.json()["database"] == "ok", "GET /health")

        register = client.post(
            f"{api}/auth/register",
            json={"email": email, "password": password, "display_name": "Smoke Tester"},
        )
        check(register.status_code == 201, "POST /auth/register")
        tokens = register.json()["tokens"]
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        me = client.get(f"{api}/auth/me", headers=headers)
        check(me.status_code == 200, "GET /auth/me")

        workspaces = client.get(f"{api}/workspaces", headers=headers)
        check(
            workspaces.status_code == 200 and len(workspaces.json()) == 1,
            "GET /workspaces (personal workspace created on signup)",
        )
        workspace_id = workspaces.json()[0]["id"]

        kits = client.get(
            f"{api}/brand-kits", params={"workspace_id": workspace_id}, headers=headers
        )
        check(
            kits.status_code == 200 and len(kits.json()) == 1 and kits.json()[0]["is_default"],
            "GET /brand-kits (default Brand Kit created automatically)",
        )
        kit_id = kits.json()[0]["id"]

        created = client.post(
            f"{api}/projects",
            headers=headers,
            json={
                "workspace_id": workspace_id,
                "workflow_type": "repurpose",
                "title": "Smoke podcast",
                "brand_kit_id": kit_id,
                "settings": {"language": "ru", "clip_length": "30-45"},
            },
        )
        check(created.status_code == 201, "POST /projects")
        project_id = created.json()["id"]

        renamed = client.patch(
            f"{api}/projects/{project_id}", headers=headers, json={"title": "Smoke renamed"}
        )
        check(
            renamed.status_code == 200 and renamed.json()["title"] == "Smoke renamed",
            "PATCH /projects/{id}",
        )

        listed = client.get(
            f"{api}/projects", params={"workspace_id": workspace_id}, headers=headers
        )
        check(listed.status_code == 200 and len(listed.json()) == 1, "GET /projects")

        unauthorised = client.get(f"{api}/projects", params={"workspace_id": workspace_id})
        check(unauthorised.status_code == 401, "GET /projects without token -> 401")

        deleted = client.delete(f"{api}/projects/{project_id}", headers=headers)
        check(deleted.status_code == 204, "DELETE /projects/{id}")

        gone = client.get(f"{api}/projects/{project_id}", headers=headers)
        check(gone.status_code == 404, "GET of deleted project -> 404")

    print("\nSmoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

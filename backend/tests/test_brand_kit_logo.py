"""Генерация логотипа бренда: запасная монограмма и привязка к бренд-киту."""

from __future__ import annotations

from tests.conftest import auth_headers, register_user


def _setup(client, email="logo@example.com"):
    data = register_user(client, email=email)
    headers = auth_headers(data["tokens"])
    workspace = client.get("/api/v1/workspaces", headers=headers).json()[0]
    kit = client.post(
        "/api/v1/brand-kits",
        headers=headers,
        json={"workspace_id": workspace["id"], "name": "Aurora Audio", "primary_color": "#22D3EE"},
    ).json()
    return headers, workspace, kit


def test_logo_generation_falls_back_to_monogram(client):
    headers, _workspace, kit = _setup(client)
    response = client.post(
        f"/api/v1/brand-kits/{kit['id']}/logo/generate",
        headers=headers,
        json={"style": "minimal"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "monogram", "в тестах провайдер подменён заглушкой"
    assert body["preview"].startswith("data:image/svg+xml;base64,")

    refreshed = client.get(f"/api/v1/brand-kits/{kit['id']}", headers=headers).json()
    assert refreshed["logo_asset_id"] == body["asset_id"]

    asset = client.get(f"/api/v1/assets/{body['asset_id']}", headers=headers).json()
    # FFmpeg не умеет SVG: при доступной графике логотип сохраняется как PNG.
    assert asset["asset_type"] == "logo"
    assert asset["size_bytes"] > 100


def test_logo_uses_brand_name_from_request(client):
    headers, _workspace, kit = _setup(client, email="logo2@example.com")
    response = client.post(
        f"/api/v1/brand-kits/{kit['id']}/logo/generate",
        headers=headers,
        json={"brand_name": "Nova Labs", "style": "bold", "accent": "#F97316"},
    )
    assert response.status_code == 200
    svg = __import__("base64").b64decode(response.json()["preview"].split(",", 1)[1]).decode()
    assert "NL" in svg, "инициалы берутся из переданного названия"


def test_generated_logo_is_sanitised(client):
    from app.services.brand_logo import _sanitize

    assert _sanitize("<svg viewBox='0 0 512 512'><script>alert(1)</script></svg>") is None
    assert _sanitize("<svg viewBox='0 0 512 512'><rect width='10' height='10'/></svg>") is not None
    assert _sanitize("not a svg") is None


PNG_DATA_URL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=="
)


def test_uploaded_logo_is_saved_and_position_applied(client):
    headers, _workspace, kit = _setup(client, email="upload-logo@example.com")
    response = client.post(
        f"/api/v1/brand-kits/{kit['id']}/logo/upload",
        headers=headers,
        json={"data_url": PNG_DATA_URL, "position": "top_right"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "upload"

    refreshed = client.get(f"/api/v1/brand-kits/{kit['id']}", headers=headers).json()
    assert refreshed["logo_asset_id"] == body["asset_id"]
    assert refreshed["logo_position"] == "top_right"

    asset = client.get(f"/api/v1/assets/{body['asset_id']}", headers=headers).json()
    assert asset["mime_type"] == "image/png"


def test_upload_rejects_non_image(client):
    headers, _workspace, kit = _setup(client, email="bad-logo@example.com")
    response = client.post(
        f"/api/v1/brand-kits/{kit['id']}/logo/upload",
        headers=headers,
        json={"data_url": "data:text/html;base64,PHNjcmlwdD4="},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_logo_type"

from fastapi.testclient import TestClient


def test_pwa_manifest_icons_and_service_worker_served(client: TestClient) -> None:
    index_res = client.get("/")
    assert index_res.status_code == 200
    assert 'rel="manifest"' in index_res.text
    assert 'name="theme-color"' in index_res.text

    manifest_res = client.get("/manifest.json")
    assert manifest_res.status_code == 200
    manifest = manifest_res.json()
    assert manifest["name"].startswith("Lexora")
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert len(manifest["icons"]) >= 2

    for icon in manifest["icons"]:
        icon_res = client.get(icon["src"])
        assert icon_res.status_code == 200

    sw_res = client.get("/service-worker.js")
    assert sw_res.status_code == 200
    assert "lexora-shell-v2" in sw_res.text
    assert 'request.method !== "GET"' in sw_res.text

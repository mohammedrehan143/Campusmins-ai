from app.core.config import Settings

def test_health_endpoint(client):
    for path in ("/health", "/api/v1/health"):
        response = client.get(path)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert data["database"] == "healthy"

def test_cors_preflight_deployed_and_local_origins(client):
    for origin in ("https://campusmindbmsit.vercel.app", "http://localhost:5173", "http://localhost:3000"):
        for path in ("/auth/login", "/api/v1/auth/login"):
            response = client.options(
                path,
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type, authorization",
                },
            )
            assert response.status_code == 200
            assert response.headers.get("access-control-allow-origin") == origin
            assert response.headers.get("access-control-allow-credentials") == "true"
            assert "POST" in response.headers.get("access-control-allow-methods", "")
            allow_headers = response.headers.get("access-control-allow-headers", "").lower()
            assert "content-type" in allow_headers
            assert "authorization" in allow_headers

def test_cors_origins_env_preserves_required_origins():
    cfg = Settings(CORS_ORIGINS="https://custom-preview.vercel.app/")
    assert "https://campusmindbmsit.vercel.app" in cfg.CORS_ORIGINS
    assert "http://localhost:5173" in cfg.CORS_ORIGINS
    assert "http://localhost:3000" in cfg.CORS_ORIGINS
    assert "https://custom-preview.vercel.app" in cfg.CORS_ORIGINS

def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "CampusMind AI" in data["message"]

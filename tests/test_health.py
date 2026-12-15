def test_root_redirects_to_exam_portal(anon_client):
    response = anon_client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/exam/"


def test_both_portals_are_served(anon_client):
    assert "<small>Admin</small>" in anon_client.get("/admin/").text
    assert "<small>Exams</small>" in anon_client.get("/exam/").text
    assert anon_client.get("/shared/common.js").status_code == 200


def test_health_checks_database(anon_client):
    response = anon_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": "available"}
    assert anon_client.get("/health/live").json() == {"status": "alive"}


def test_security_headers_and_request_id(anon_client):
    r = anon_client.get("/health/live")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-request-id"]

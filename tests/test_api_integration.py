"""Fast, isolated API integration tests covering auth, IDOR, validation, rate limit, and PDF."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.v1 import auth as auth_router
from backend.app.v1 import reports as reports_router
from backend.core import rate_limit
from backend.core.security import create_access_token, get_password_hash
from backend.database.session import get_db
from backend.models.company import Company
from backend.models.filing import Filing
from backend.models.report import Report
from backend.models.user import User


class _FakeQuery:
    def __init__(self, rows):
        self._rows = list(rows)

    def filter(self, *criteria):
        rows = self._rows
        for expr in criteria:
            left = expr.left.key
            right = expr.right.value
            rows = [r for r in rows if getattr(r, left) == right]
        return _FakeQuery(rows)

    def order_by(self, *_args):
        return self

    def offset(self, n):
        return _FakeQuery(self._rows[n:])

    def limit(self, n):
        return _FakeQuery(self._rows[:n])

    def count(self):
        return len(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class _FakeDB:
    def __init__(self):
        self.tables = {User: [], Company: [], Filing: [], Report: []}
        self._next_id = 1

    def query(self, model):
        return _FakeQuery(self.tables[model])

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = self._next_id
            self._next_id += 1
        self.tables[type(obj)].append(obj)

    def commit(self):
        return None

    def refresh(self, _obj):
        return None


class _FakeAsyncRedis:
    def __init__(self):
        self.counts = {}
        self.kv = {}

    async def eval(self, _script, _numkeys, key, _ttl):
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def set(self, key, value, ex=None):
        self.kv[key] = value

    async def aclose(self):
        return None


@pytest.fixture()
def api_env(monkeypatch):
    db = _FakeDB()
    owner = User(
        id=1,
        email="owner@example.com",
        hashed_password=get_password_hash("OwnerPass!1"),
        role="viewer",
        is_active=True,
    )
    other = User(
        id=2,
        email="other@example.com",
        hashed_password=get_password_hash("OtherPass!2"),
        role="viewer",
        is_active=True,
    )
    admin = User(
        id=3,
        email="admin@example.com",
        hashed_password=get_password_hash("AdminPass!3"),
        role="admin",
        is_active=True,
    )
    inactive = User(
        id=4,
        email="inactive@example.com",
        hashed_password=get_password_hash("Inactive!4"),
        role="viewer",
        is_active=False,
    )
    db.tables[User].extend([owner, other, admin, inactive])

    company = Company(id=10, ticker="AAPL", name="Apple Inc.", sector="Technology")
    db.tables[Company].append(company)
    db.tables[Filing].append(
        Filing(
            id=20,
            company_id=10,
            accession_number="AAPL 10-K 2025-10-31",
            form_type="10-K",
            risk_factors="Risk text",
            mda="MD&A text",
        )
    )

    fake_redis = _FakeAsyncRedis()
    rate_limit.init_rate_limiter(fake_redis)
    monkeypatch.setattr(auth_router.redis, "from_url", lambda *a, **kw: fake_redis)

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db

    fake_task = SimpleNamespace(
        delay=lambda ticker, cik: SimpleNamespace(id=f"task-{ticker}-{cik}"),
        AsyncResult=lambda _tid: SimpleNamespace(
            status="PENDING", successful=lambda: False, failed=lambda: False, result=None
        ),
    )
    monkeypatch.setattr(reports_router, "generate_research_report_task", fake_task)

    client = TestClient(app)
    yield SimpleNamespace(
        client=client,
        db=db,
        redis=fake_redis,
        owner_hdr={"Authorization": f"Bearer {create_access_token({'sub': owner.email})}"},
        other_hdr={"Authorization": f"Bearer {create_access_token({'sub': other.email})}"},
        admin_hdr={"Authorization": f"Bearer {create_access_token({'sub': admin.email})}"},
    )
    app.dependency_overrides.clear()
    rate_limit.close_rate_limiter()


def test_health_includes_security_headers(api_env):
    resp = api_env.client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_login_and_me_flows(api_env):
    bad = api_env.client.post(
        "/v1/auth/login", data={"username": "owner@example.com", "password": "wrong"}
    )
    assert bad.status_code == 401

    inactive = api_env.client.post(
        "/v1/auth/login", data={"username": "inactive@example.com", "password": "Inactive!4"}
    )
    assert inactive.status_code == 400

    ok = api_env.client.post(
        "/v1/auth/login", data={"username": "owner@example.com", "password": "OwnerPass!1"}
    )
    assert ok.status_code == 200
    token = ok.json()["access_token"]
    me = api_env.client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"


def test_login_rate_limit_returns_429(api_env):
    codes = [
        api_env.client.post(
            "/v1/auth/login", data={"username": "nobody@example.com", "password": "x"}
        ).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


def test_company_and_filings_read_real_db_rows(api_env):
    assert api_env.client.get("/company/AAPL").status_code == 401
    assert api_env.client.get("/company/ZZZZ", headers=api_env.owner_hdr).status_code == 404

    company = api_env.client.get("/company/AAPL", headers=api_env.owner_hdr)
    assert company.status_code == 200
    assert company.json()["name"] == "Apple Inc."

    filings = api_env.client.get("/filings/AAPL", headers=api_env.owner_hdr)
    assert filings.status_code == 200
    assert filings.json()["total"] == 1
    assert filings.json()["filings"][0]["has_risk_factors"] is True


def test_reports_idor_failure_ws_ticket_and_pdf(api_env):
    assert (
        api_env.client.post("/reports/BADTICKER?cik=1", headers=api_env.owner_hdr).status_code
        == 400
    )
    assert (
        api_env.client.post("/reports/AAPL?cik=notacik", headers=api_env.owner_hdr).status_code
        == 400
    )

    queued = api_env.client.post("/reports/BRK.B?cik=0001067983", headers=api_env.owner_hdr)
    assert queued.status_code == 200
    tid = queued.json()["task_id"]

    # Owner and admin allowed; other user blocked (404)
    assert api_env.client.get(f"/reports/task/{tid}", headers=api_env.owner_hdr).status_code == 200
    assert api_env.client.get(f"/reports/task/{tid}", headers=api_env.admin_hdr).status_code == 200
    assert api_env.client.get(f"/reports/task/{tid}", headers=api_env.other_hdr).status_code == 404

    # Other user cannot list owner's report or mint WS ticket
    assert api_env.client.get("/reports", headers=api_env.other_hdr).json()["total"] == 0
    assert (
        api_env.client.post(
            "/v1/auth/ws-ticket", headers=api_env.other_hdr, json={"task_id": tid}
        ).status_code
        == 404
    )
    ticket_resp = api_env.client.post(
        "/v1/auth/ws-ticket", headers=api_env.owner_hdr, json={"task_id": tid}
    )
    assert ticket_resp.status_code == 200
    assert f"ws_ticket:{ticket_resp.json()['ticket']}" in api_env.redis.kv

    # PDF not ready -> 409
    assert (
        api_env.client.get(f"/reports/task/{tid}/pdf", headers=api_env.owner_hdr).status_code == 409
    )

    # Mark report SUCCESS and verify PDF download + IDOR block
    report = api_env.db.tables[Report][0]
    report.status = "SUCCESS"
    report.result_json = {
        "ticker": "BRK.B",
        "recommendation": "HOLD",
        "confidence": 0.5,
        "committee_feedback": "Verified test summary.",
        "bull_case": [],
        "bear_case": [],
        "risk_factors": [],
        "valuation": [],
    }
    pdf = api_env.client.get(f"/reports/task/{tid}/pdf", headers=api_env.owner_hdr)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
    assert (
        api_env.client.get(f"/reports/task/{tid}/pdf", headers=api_env.other_hdr).status_code == 404
    )

    # Mark FAILURE and verify error message is exposed safely
    report.status = "FAILURE"
    report.error_message = "No Risk Factors found"
    failed = api_env.client.get(f"/reports/task/{tid}", headers=api_env.owner_hdr)
    assert failed.status_code == 200
    assert failed.json()["report_status"] == "FAILURE"
    assert failed.json()["error"] == "No Risk Factors found"

import copy
from datetime import datetime, timezone

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError

import main




class FakeCursor:
    """Minimal MongoDB cursor supporting sorting."""

    def __init__(self, documents):
        self.documents = documents

    def sort(self, field, direction):
        self.documents.sort(
            key=lambda document: document.get(field) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=direction < 0,
        )
        return self

    def __iter__(self):
        return iter(self.documents)

class FakeCollection:
    """In-memory URL database used only during tests."""

    def __init__(self):
        self.documents = {}

    def insert_one(self, document, session=None):
        code = document["short_code"]

        if code in self.documents:
            raise DuplicateKeyError("Short code already exists")

        self.documents[code] = document.copy()

    def find_one(self, query):
        for document in self.documents.values():
            if all(document.get(key) == value for key, value in query.items()):
                return document
        return None

    def find(self, query, projection=None):
        documents = [
            document.copy()
            for document in self.documents.values()
            if all(
                document.get(key) == value
                for key, value in query.items()
            )
        ]

        if projection:
            included_fields = [
                key for key, value in projection.items() if value == 1
            ]
            documents = [
                {key: document[key] for key in included_fields if key in document}
                for document in documents
            ]

        return FakeCursor(documents)

    def update_one(self, query, update, session=None):
        document = self.find_one(query)

        if document:
            document["clicks"] += update["$inc"]["clicks"]


class FakeClickEvents:
    """In-memory click-event database used only during tests."""

    def __init__(self):
        self.events = []

    def insert_one(self, document, session=None):
        self.events.append(document.copy())

    def aggregate(self, pipeline):
        match = pipeline[0]["$match"]
        short_code = match["short_code"]
        start_date = match["clicked_at"]["$gte"]

        daily_counts = {}

        for event in self.events:
            if (
                event["short_code"] == short_code
                and event["clicked_at"] >= start_date
            ):
                day = event["clicked_at"].strftime("%Y-%m-%d")
                daily_counts[day] = daily_counts.get(day, 0) + 1

        return [
            {"_id": day, "clicks": count}
            for day, count in daily_counts.items()
        ]


class FakeTransaction:
    """Simulates transaction commit and rollback in the in-memory tests."""

    def __init__(self, database, events):
        self.database = database
        self.events = events

    def __enter__(self):
        self.documents_snapshot = copy.deepcopy(self.database.documents)
        self.events_snapshot = copy.deepcopy(self.events.events)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            self.database.documents.clear()
            self.database.documents.update(self.documents_snapshot)
            self.events.events[:] = self.events_snapshot
        return False


class FakeSession:
    def __init__(self, database, events):
        self.database = database
        self.events = events

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def with_transaction(self, callback):
        with FakeTransaction(self.database, self.events):
            return callback(self)


class FakeMongoClient:
    def __init__(self, database, events):
        self.database = database
        self.events = events

    def start_session(self):
        return FakeSession(self.database, self.events)


@pytest.fixture
def client(monkeypatch):
    fake_collection = FakeCollection()
    fake_click_events = FakeClickEvents()

    fake_user = {
        "_id": ObjectId(),
        "email": "test@example.com",
    }

    monkeypatch.setattr(main, "collection", fake_collection)
    monkeypatch.setattr(main, "click_events", fake_click_events)
    monkeypatch.setattr(
        main, "client", FakeMongoClient(fake_collection, fake_click_events)
    )

    main.app.dependency_overrides[main.get_current_user] = lambda: fake_user

    with TestClient(main.app, follow_redirects=False) as test_client:
        yield test_client, fake_collection, fake_click_events, fake_user

    main.app.dependency_overrides.clear()


def test_create_short_url(client):
    test_client, database, _, user = client

    response = test_client.post(
        "/shorten",
        json={
            "long_url": "https://www.microsoft.com",
            "custom_code": "microsoft-test",
        },
    )

    assert response.status_code == 201
    assert response.json()["short_code"] == "microsoft-test"
    assert "microsoft-test" in database.documents
    assert database.documents["microsoft-test"]["owner_id"] == str(user["_id"])


def test_duplicate_custom_code_returns_409(client):
    test_client, _, _, _ = client

    payload = {
        "long_url": "https://www.microsoft.com",
        "custom_code": "duplicate-test",
    }

    first_response = test_client.post("/shorten", json=payload)
    second_response = test_client.post("/shorten", json=payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_invalid_url_returns_422(client):
    test_client, _, _, _ = client

    response = test_client.post(
        "/shorten",
        json={"long_url": "not-a-valid-url"},
    )

    assert response.status_code == 422


def test_invalid_custom_code_returns_422(client):
    test_client, _, _, _ = client

    response = test_client.post(
        "/shorten",
        json={
            "long_url": "https://www.microsoft.com",
            "custom_code": "test@123",
        },
    )

    assert response.status_code == 422


def test_redirect_increments_click_count_and_records_event(client):
    test_client, database, events, _ = client

    database.documents["abc123"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "abc123",
        "clicks": 0,
    }

    response = test_client.get("/abc123")

    assert response.status_code == 307
    assert response.headers["location"] == "https://www.microsoft.com"
    assert database.documents["abc123"]["clicks"] == 1

    assert len(events.events) == 1
    assert events.events[0]["short_code"] == "abc123"
    assert isinstance(events.events[0]["clicked_at"], datetime)
    assert events.events[0]["clicked_at"].tzinfo is not None


def test_missing_short_url_returns_404(client):
    test_client, _, _, _ = client

    response = test_client.get("/unknown123")

    assert response.status_code == 404


def test_get_url_stats(client):
    test_client, database, _, user = client

    database.documents["stats123"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "stats123",
        "clicks": 5,
        "owner_id": str(user["_id"]),
    }

    response = test_client.get("/stats/stats123")

    assert response.status_code == 200
    assert response.json()["clicks"] == 5


def test_user_cannot_access_another_users_stats(client):
    test_client, database, _, _ = client

    database.documents["private123"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "private123",
        "clicks": 5,
        "owner_id": str(ObjectId()),
    }

    response = test_client.get("/stats/private123")

    assert response.status_code == 404


def test_analytics_returns_daily_click_counts(client):
    test_client, database, events, user = client

    database.documents["analytics123"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "analytics123",
        "clicks": 2,
        "owner_id": str(user["_id"]),
    }

    now = datetime.now(timezone.utc)

    events.insert_one({
        "short_code": "analytics123",
        "clicked_at": now,
    })
    events.insert_one({
        "short_code": "analytics123",
        "clicked_at": now,
    })

    response = test_client.get("/analytics/analytics123?days=7")

    assert response.status_code == 200

    result = response.json()

    assert result["short_code"] == "analytics123"
    assert result["total_clicks"] == 2
    assert result["period_days"] == 7
    assert len(result["daily_clicks"]) == 7
    assert sum(day["clicks"] for day in result["daily_clicks"]) == 2
    assert result["daily_clicks"][-1]["clicks"] == 2


def test_analytics_unknown_url_returns_404(client):
    test_client, _, _, _ = client

    response = test_client.get("/analytics/unknown123")

    assert response.status_code == 404


def test_analytics_rejects_invalid_period(client):
    test_client, database, _, user = client

    database.documents["analytics123"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "analytics123",
        "clicks": 0,
        "owner_id": str(user["_id"]),
    }

    response = test_client.get("/analytics/analytics123?days=365")

    assert response.status_code == 422

def test_same_url_reuses_code_per_user(client, monkeypatch):
    test_client, database, _, first_user = client

    generated_codes = iter(["user001", "user002"])
    monkeypatch.setattr(main, "generate_code", lambda: next(generated_codes))

    payload = {"long_url": "https://www.microsoft.com"}

    first = test_client.post("/shorten", json=payload)
    second = test_client.post("/shorten", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["short_code"] == "user001"
    assert second.json()["short_code"] == "user001"
    assert len(database.documents) == 1

    second_user = {"_id": ObjectId(), "email": "another@example.com"}
    main.app.dependency_overrides[main.get_current_user] = lambda: second_user

    third = test_client.post("/shorten", json=payload)

    assert third.status_code == 201
    assert third.json()["short_code"] == "user002"
    assert len(database.documents) == 2
    assert database.documents["user001"]["owner_id"] == str(first_user["_id"])
    assert database.documents["user002"]["owner_id"] == str(second_user["_id"])


def test_redirect_runs_background_analytics(client, monkeypatch):
    test_client, database, events, _ = client

    database.documents["background1"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "background1",
        "clicks": 0,
    }

    scheduled_codes = []
    original_record_click = main.record_click

    def tracked_record_click(short_code):
        scheduled_codes.append(short_code)
        original_record_click(short_code)

    monkeypatch.setattr(main, "record_click", tracked_record_click)

    response = test_client.get("/background1")

    assert response.status_code == 307
    assert response.headers["location"] == "https://www.microsoft.com"
    assert scheduled_codes == ["background1"]
    assert database.documents["background1"]["clicks"] == 1
    assert len(events.events) == 1
    assert events.events[0]["short_code"] == "background1"
    assert isinstance(events.events[0]["clicked_at"], datetime)
    assert events.events[0]["clicked_at"].tzinfo is not None

def test_deduplication_conflict_returns_existing_link(client, monkeypatch):
    test_client, database, _, user = client
    original_insert_one = database.insert_one

    def simulate_concurrent_insert(document):
        if "dedup_key" in document:
            winner = dict(document)
            winner["short_code"] = "winner01"
            database.documents["winner01"] = winner
            raise DuplicateKeyError("Simulated deduplication conflict")

        return original_insert_one(document)

    monkeypatch.setattr(
        main.collection,
        "insert_one",
        simulate_concurrent_insert,
    )
    monkeypatch.setattr(main, "generate_code", lambda: "loser01")

    response = test_client.post(
        "/shorten",
        json={"long_url": "https://example.com/race-test"},
    )

    assert response.status_code == 201
    assert response.json()["short_code"] == "winner01"
    assert "loser01" not in database.documents
    assert database.documents["winner01"]["owner_id"] == str(user["_id"])

def test_user_cannot_access_another_users_analytics(client):
    test_client, database, _, _ = client

    database.documents["private123"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "private123",
        "clicks": 5,
        "owner_id": str(ObjectId()),
    }

    response = test_client.get("/analytics/private123")

    assert response.status_code == 404
    assert response.json()["detail"] == "Short URL not found"

def test_user_only_sees_their_own_links(client):
    test_client, database, _, user = client

    database.documents["my-link"] = {
        "long_url": "https://example.com/mine",
        "short_code": "my-link",
        "clicks": 3,
        "owner_id": str(user["_id"]),
        "created_at": datetime.now(timezone.utc),
    }

    database.documents["other-link"] = {
        "long_url": "https://example.com/other",
        "short_code": "other-link",
        "clicks": 7,
        "owner_id": str(ObjectId()),
        "created_at": datetime.now(timezone.utc),
    }

    response = test_client.get("/links")

    assert response.status_code == 200

    links = response.json()["links"]
    codes = [link["short_code"] for link in links]

    assert codes == ["my-link"]


def test_click_transaction_rolls_back_when_counter_update_fails(client, monkeypatch):
    _, database, events, _ = client

    database.documents["rollback1"] = {
        "long_url": "https://www.microsoft.com",
        "short_code": "rollback1",
        "clicks": 0,
    }

    def fail_update(query, update, session=None):
        raise RuntimeError("Simulated counter update failure")

    monkeypatch.setattr(database, "update_one", fail_update)

    main.record_click("rollback1")

    assert database.documents["rollback1"]["clicks"] == 0
    assert events.events == []

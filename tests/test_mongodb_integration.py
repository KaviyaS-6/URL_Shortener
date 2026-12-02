import os
import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest

import main


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_MONGODB_INTEGRATION") != "1",
    reason="Set RUN_MONGODB_INTEGRATION=1 to run real MongoDB tests",
)


def test_concurrent_clicks_are_recorded_atomically():
    code = "integration" + secrets.token_hex(5)
    total_clicks = 10

    try:
        main.collection.insert_one({
            "short_code": code,
            "long_url": "https://example.com",
            "clicks": 0,
        })

        with ThreadPoolExecutor(max_workers=total_clicks) as executor:
            list(executor.map(main.record_click, [code] * total_clicks))

        link = main.collection.find_one({"short_code": code})
        event_count = main.click_events.count_documents(
            {"short_code": code}
        )

        assert link["clicks"] == total_clicks
        assert event_count == total_clicks

    finally:
        main.collection.delete_one({"short_code": code})
        main.click_events.delete_many({"short_code": code})

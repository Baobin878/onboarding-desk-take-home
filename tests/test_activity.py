from contextlib import closing
from datetime import datetime

from backend.activity import Activity


def test_activity_orders_by_instant_then_insertion_when_clock_is_fixed():
    with closing(Activity(":memory:")) as log:
        # The oldest request finishes last. The first two share the same APP_NOW instant.
        for case_id, at in [
            ("first", "2026-11-10T03:00:00Z"),
            ("second", "2026-11-09T21:00:00-06:00"),
            ("oldest", "2026-11-10T02:59:59Z"),
        ]:
            log.record(datetime.fromisoformat(at), "sam@example.test", "claim", case_id, None, None, "conflict")

        rows = log.page(None, 1, 2)["rows"] + log.page(None, 2, 2)["rows"]
        assert [row["caseId"] for row in rows] == ["second", "first", "oldest"]
        assert rows[0]["at"] == rows[1]["at"] == "2026-11-10T03:00:00.000000+00:00"

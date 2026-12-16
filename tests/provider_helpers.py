"""Documented admin HTTP fixtures and public sync invocation for offline workflows."""

SYNC = [
    "accounting",
    "sync",
    "--organization-id",
    "org-test",
    "--start-time",
    "2026-01-01T00:00:00Z",
    "--end-time",
    "2026-01-03T00:00:00Z",
]


def page(*rows, second=False, cursor=None):
    return {
        "object": "page",
        "data": [
            {
                "object": "bucket",
                "start_time": 1767312000 if second else 1767225600,
                "end_time": 1767398400 if second else 1767312000,
                "results": list(rows),
            }
        ],
        "has_more": cursor is not None,
        "next_page": cursor,
    }


def sync(client, database, **overrides):
    return client.sync(
        database,
        **{
            "organization_id": "org-test",
            "project_ids": [],
            "start_time": SYNC[5],
            "end_time": SYNC[7],
            **overrides,
        },
    )

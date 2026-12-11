from app import app
from types import SimpleNamespace
from unittest.mock import patch


def test_alert_admin_lookup_uses_existing_profile_columns():
    from observability.alerts import notify_administrators

    class FakeQuery:
        def __init__(self, client, table_name):
            self.client = client
            self.table_name = table_name

        def select(self, columns):
            self.client.selected_columns = columns
            return self

        def eq(self, *_args):
            return self

        def insert(self, _payload):
            return self

        def execute(self):
            rows = self.client.rows if self.table_name == "profiles" else []
            return SimpleNamespace(data=rows)

    class FakeClient:
        def __init__(self):
            self.rows = [{
                "id": "00000000-0000-4000-8000-000000000123",
                "email": "admin@example.test",
                "role": "admin",
            }]
            self.selected_columns = None

        def table(self, table_name):
            return FakeQuery(self, table_name)

    client = FakeClient()
    with app.app_context(), patch(
        "data.notifications.Notification.create",
        return_value={"success": True},
    ), patch(
        "push_notifications.send_notification",
        return_value={"success": True},
    ):
        result = notify_administrators(
            {"id": "incident-1", "severity": "high", "name": "Test", "message": "Test alert"},
            client=client,
        )

    assert "is_admin" not in client.selected_columns
    assert result == {"success": True, "sent": 1, "failed": 0, "admins": 1}

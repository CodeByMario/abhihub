from unittest.mock import MagicMock, patch

from flask import Flask
from routes.api import api_bp


def test_guide_progress_round_trip():
    app = Flask(__name__)
    app.secret_key = "test"
    app.register_blueprint(api_bp)
    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": "test-user"}

    database = MagicMock()
    query = database.table.return_value
    query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [
        {"guide_status": "completed", "guide_path": "find"}
    ]
    query.update.return_value.eq.return_value.execute.return_value.data = [{"id": "test-user"}]
    with patch("routes.api.init_supabase", return_value=database):
        assert client.get("/api/first-visit-guide").json["progress"]["guide_path"] == "find"
        assert client.post("/api/first-visit-guide", json={"status": "completed", "path": "find"}).status_code == 200
        assert query.update.call_args.args[0]["guide_status"] == "completed"
        assert client.post("/api/first-visit-guide", json={"status": "skipped"}).status_code == 200
        assert client.post("/api/first-visit-guide", json={"status": "completed"}).status_code == 400
        assert client.post("/api/first-visit-guide", json={"status": "other", "path": "find"}).status_code == 400

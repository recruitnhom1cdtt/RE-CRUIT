"""RE:CRUIT 2.0 has no per-position CV upload: screening runs are started by the Evidence Evaluation Agent on
pool CV versions. The screening pipeline itself (parse, redact, judge, verify, score) is unchanged, so these
tests start a run through the service, the way the agent does, and keep the old response shape."""

from app.api import runs as runs_api
from app.core.errors import AppError
from app.services import runs


class _Resp:
    def __init__(self, status_code: int, body: dict):
        self.status_code, self._body = status_code, body
        self.text = str(body)

    def json(self) -> dict:
        return self._body


def start_run(client, headers: dict, data: dict, files: list) -> _Resp:
    if headers.get("X-Role") != "hr":
        return _Resp(403, {"error": {"code": "forbidden", "message": "HR only", "details": {}}})
    factory = runs_api.execution_overrides.get("session_factory")
    payload = [(name, content) for _, (name, content) in files]
    with factory() as db:
        try:
            run, cv_inputs = runs.create_run(db, int(data["rubric_id"]), payload)
        except AppError as exc:
            return _Resp(exc.status_code, {"error": {"code": exc.code, "message": exc.message, "details": {}}})
        body = runs.serialize_run(db, run)
    runs.execute_run(run.id, cv_inputs, **runs_api.execution_overrides)
    return _Resp(200, body)

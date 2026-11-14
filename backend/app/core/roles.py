"""Simulated role selection (PROJECT_CONTEXT §3).

There is deliberately no authentication in the MVP. The frontend sends the selected role in
the `X-Role` header and the backend enforces the three role-gated actions:
  (a) only HR marks a rubric as reviewed,
  (b) only HR reads the Candidate ID <-> identity mapping,
  (c) only Hiring Manager approves and locks a rubric.
This is a demo simulation, NOT production security.
"""

from enum import Enum
from typing import Annotated

from fastapi import Depends, Header

from app.core.errors import AppError


class Role(str, Enum):
    hr = "hr"
    hiring_manager = "hiring_manager"


ROLE_LABELS_VI = {Role.hr: "HR / Recruiter", Role.hiring_manager: "Hiring Manager"}


def current_role(x_role: Annotated[str | None, Header(alias="X-Role")] = None) -> Role:
    if x_role is None:
        raise AppError("missing_role", "Vui lòng chọn vai trò (HR hoặc Hiring Manager).", 401)
    try:
        return Role(x_role)
    except ValueError as exc:
        raise AppError("invalid_role", "Vai trò không hợp lệ.", 400, {"allowed": [r.value for r in Role]}) from exc


def require_role(*allowed: Role):
    def _dep(role: Annotated[Role, Depends(current_role)]) -> Role:
        if role not in allowed:
            raise AppError(
                "forbidden_role",
                "Vai trò hiện tại không được phép thực hiện thao tác này.",
                403,
                {"required": [r.value for r in allowed], "current": role.value},
            )
        return role

    return _dep

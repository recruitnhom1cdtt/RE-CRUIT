"""Deterministic fake LLM for tests (no network)."""

from app.services.llm import LLMCallMeta


class FakeLLM:
    """Returns queued responses per schema name; records every call for assertions."""

    def __init__(self, responses: dict[str, list]):
        self.responses = {k: list(v) for k, v in responses.items()}
        self.calls: list[dict] = []

    def generate(self, schema, system_instruction, task, documents, prompt_name, prompt_version):
        self.calls.append({"schema": schema.__name__, "system": system_instruction, "task": task,
                           "documents": documents})
        queue = self.responses[schema.__name__]
        raw = queue.pop(0) if len(queue) > 1 else queue[0]
        obj = raw if isinstance(raw, schema) else schema.model_validate(raw)
        return obj, LLMCallMeta(model="fake", prompt_name=prompt_name, prompt_version=prompt_version,
                                attempts=1, latency_ms=0)


JD_ANALYSIS = {
    "title": "Thực tập sinh Business Analyst – Dự án HRM",
    "seniority": "intern",
    "language": "vi",
    "responsibilities": ["Phân tích và làm rõ yêu cầu"],
    "skills": ["Draw.io, Figma, Excel", "ERD"],
    "experience": ["Ít nhất 1 đồ án có tài liệu BA"],
    "education": ["Sinh viên năm cuối HTTTQL/CNTT"],
    "domain_knowledge": [],
    "eligibility_or_logistics": ["Thứ 2 – Thứ 6, 8h30 – 17h30"],
    "nice_to_have": ["Nghiệp vụ nhân sự"],
}


def _crit(name, priority, group, evidence=None):
    return {
        "name": name, "description": f"Mô tả {name}", "priority": priority, "competency_group": group,
        "supported_descriptor": "Có bằng chứng cụ thể", "partial_descriptor": "Có đề cập nhưng chưa rõ",
        "accepted_evidence_types": evidence or [], "jd_requirement": name,
    }


GROUPS = ["Phân tích yêu cầu", "Tài liệu & mô hình hóa", "Công cụ & nền tảng", "Giao tiếp & nghiệp vụ"]

RUBRIC_PROPOSAL = {
    "competency_groups": GROUPS,
    "criteria": [
        _crit("Viết tài liệu BA (SRS/User Story/Use Case)", "must_have", GROUPS[1], ["course_project"]),
        _crit("Hiểu CSDL/ERD", "must_have", GROUPS[2]),
        _crit("Dùng Draw.io/Figma/Excel", "must_have", GROUPS[2]),
        _crit("Phân tích, làm rõ yêu cầu", "should_have", GROUPS[0]),
        _crit("Viết tài liệu mạch lạc, chủ động hỏi", "should_have", GROUPS[3]),
        _crit("Nghiệp vụ nhân sự", "nice_to_have", GROUPS[3]),
    ],
    "excluded_requirements": [{"requirement": "Làm việc Thứ 2 – Thứ 6", "reason": "Không kiểm chứng được qua CV"}],
    "rationale": "test",
}

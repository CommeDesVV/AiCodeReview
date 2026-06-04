from pydantic import ValidationError

from app.models import ReviewSet, Severity

_SEVERITY_ORDER = {
    Severity.critical: 0,
    Severity.high: 1,
    Severity.medium: 2,
    Severity.low: 3,
    Severity.info: 4,
}


def parse_review_result(raw: dict) -> ReviewSet:
    """Validate and clean the raw LLM tool output into a ReviewSet."""
    try:
        review_set = ReviewSet(**raw)
    except ValidationError as e:
        raise ValueError(f"Invalid review output structure: {e}") from e

    review_set.findings.sort(
        key=lambda f: (_SEVERITY_ORDER.get(f.severity, 99), f.file_path, f.line_start)
    )

    return review_set

from difflib import SequenceMatcher


def _title_similar(t1: str, t2: str) -> bool:
    """Check if two finding titles likely describe the same issue."""
    return SequenceMatcher(None, t1.lower(), t2.lower()).ratio() > 0.6


def _match_finding(of, new_list, new_used, level: int):
    """Try to match an old finding against unused new findings at given level.

    Level 1: file_path + category + line within ±5
    Level 2: file_path + title similarity > 0.6
    Level 3: file_path + category (ignore line number)
    Returns (index_in_new_list, match_dict) or (None, None).
    """
    for i, nf in enumerate(new_list):
        if i in new_used:
            continue
        if nf.file_path != of.file_path:
            continue

        if level == 1:
            if nf.category == of.category and abs(nf.line_start - of.line_start) <= 5:
                return i, {"old": _finding_dict(of), "new": _finding_dict(nf)}
        elif level == 2:
            if _title_similar(nf.title, of.title):
                return i, {"old": _finding_dict(of), "new": _finding_dict(nf)}
        elif level == 3:
            if nf.category == of.category:
                return i, {"old": _finding_dict(of), "new": _finding_dict(nf)}

    return None, None


def match_findings(old_findings, new_findings):
    """Compare two sets of findings and classify them using multi-level matching.

    Matching levels (applied in order, first match wins):
      1. Same file_path + category + line within 5 rows
      2. Same file_path + title similarity > 60%
      3. Same file_path + category (line-agnostic)

    Findings with status="rejected" in the old set are skipped — they are
    considered confirmed false positives and won't appear in fixed or remaining.

    Returns (fixed, remaining, new_findings) where each is a list.
    - fixed: findings that existed in old but not in new (matched none of the levels)
    - remaining: findings that exist in both (matched at any level)
    - new_findings: findings that exist in new but not in old
    """
    old_list = list(old_findings)
    new_list = list(new_findings)

    fixed = []
    remaining = []
    added = []

    new_used = set()
    for of in old_list:
        # Skip rejected findings — user confirmed them as false positives
        of_status = getattr(of, "status", "")
        if of_status == "rejected":
            continue
        matched = False
        for level in (1, 2, 3):
            idx, data = _match_finding(of, new_list, new_used, level)
            if idx is not None:
                new_used.add(idx)
                remaining.append(data)
                matched = True
                break
        if not matched:
            fixed.append(_finding_dict(of))

    for i, nf in enumerate(new_list):
        if i not in new_used:
            added.append(_finding_dict(nf))

    return fixed, remaining, added


def _finding_dict(f):
    """Convert a Finding ORM object or Pydantic model to a dict."""
    status = getattr(f, "status", "")
    if hasattr(f, "__table__"):  # SQLAlchemy model
        return {
            "id": f.id,
            "file_path": f.file_path,
            "line_start": f.line_start,
            "line_end": f.line_end,
            "severity": f.severity,
            "category": f.category,
            "title": f.title,
            "description": f.description,
            "suggested_fix": f.suggested_fix,
            "status": status,
        }
    return {
        "id": getattr(f, "id", ""),
        "file_path": f.file_path,
        "line_start": f.line_start,
        "line_end": f.line_end,
        "severity": f.severity.value if hasattr(f.severity, "value") else f.severity,
        "category": f.category.value if hasattr(f.category, "value") else f.category,
        "title": f.title,
        "description": f.description,
        "suggested_fix": f.suggested_fix,
        "status": status,
    }
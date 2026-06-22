"""Admin-only CRUD for review rules (built-in + custom)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.db_models import Rule as DBRule
from app.models import RuleIn, RuleOut

router = APIRouter(prefix="/api/rules", tags=["rules"])


def _rule_to_out(r: DBRule) -> RuleOut:
    return RuleOut(
        id=r.id, language=r.language, rule_type=r.rule_type,
        severity=r.severity, title=r.title, description=r.description,
        enabled=r.enabled, source=r.source or "custom",
        created_at=r.created_at,
    )


@router.get("")
def list_rules(
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """List all rules (built-in + custom), ordered by source then language."""
    rules = db.query(DBRule).order_by(DBRule.source, DBRule.language, DBRule.rule_type, DBRule.title).all()
    return [_rule_to_out(r) for r in rules]


@router.post("")
def create_rule(
    body: RuleIn,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create a custom rule."""
    rule = DBRule(
        language=body.language, rule_type=body.rule_type,
        severity=body.severity, title=body.title,
        description=body.description, enabled=body.enabled,
        source="custom",
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_to_out(rule)


@router.put("/{rule_id}")
def update_rule(
    rule_id: str, body: RuleIn,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Update a rule. Built-in rules can only toggle enabled."""
    rule = db.query(DBRule).filter(DBRule.id == rule_id).first()
    if not rule:
        raise HTTPException(404, "Rule not found")

    if rule.source == "builtin":
        # Built-in: only toggle enabled, keep other fields unchanged
        rule.enabled = body.enabled
    else:
        rule.language = body.language
        rule.rule_type = body.rule_type
        rule.severity = body.severity
        rule.title = body.title
        rule.description = body.description
        rule.enabled = body.enabled

    db.commit()
    db.refresh(rule)
    return _rule_to_out(rule)


@router.delete("/{rule_id}")
def delete_rule(
    rule_id: str,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Delete a custom rule. Built-in rules cannot be deleted."""
    rule = db.query(DBRule).filter(DBRule.id == rule_id).first()
    if not rule:
        raise HTTPException(404, "Rule not found")
    if rule.source == "builtin":
        raise HTTPException(400, "Cannot delete built-in rules")
    db.delete(rule)
    db.commit()
    return {"ok": True}

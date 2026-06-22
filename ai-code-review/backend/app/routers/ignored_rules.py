"""Admin CRUD for ignored rules (whitelist)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.db_models import IgnoredRule as DBIgnoredRule

router = APIRouter(prefix="/api/ignored-rules", tags=["ignored-rules"])


@router.get("")
def list_ignored_rules(
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    rules = db.query(DBIgnoredRule).order_by(DBIgnoredRule.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "rule_name": r.rule_name,
            "rule_type": r.rule_type,
            "pattern": r.pattern,
            "enabled": r.enabled,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rules
    ]


@router.post("")
def create_ignored_rule(
    body: dict,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    name = body.get("rule_name", "").strip()
    pattern = body.get("pattern", "").strip()
    rule_type = body.get("rule_type", "Bug")
    if not name or not pattern:
        raise HTTPException(400, "rule_name and pattern are required")
    rule = DBIgnoredRule(rule_name=name, rule_type=rule_type, pattern=pattern)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {
        "id": rule.id,
        "rule_name": rule.rule_name,
        "rule_type": rule.rule_type,
        "pattern": rule.pattern,
        "enabled": rule.enabled,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
    }


@router.put("/{rule_id}")
def update_ignored_rule(
    rule_id: str, body: dict,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    rule = db.query(DBIgnoredRule).filter(DBIgnoredRule.id == rule_id).first()
    if not rule:
        raise HTTPException(404, "Rule not found")
    if "rule_name" in body:
        rule.rule_name = body["rule_name"]
    if "rule_type" in body:
        rule.rule_type = body["rule_type"]
    if "pattern" in body:
        rule.pattern = body["pattern"]
    if "enabled" in body:
        rule.enabled = body["enabled"]
    db.commit()
    return {"ok": True}


@router.delete("/{rule_id}")
def delete_ignored_rule(
    rule_id: str,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    rule = db.query(DBIgnoredRule).filter(DBIgnoredRule.id == rule_id).first()
    if not rule:
        raise HTTPException(404, "Rule not found")
    db.delete(rule)
    db.commit()
    return {"ok": True}

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.budget_agent import budget_agent
from app.api.deps import get_current_user, get_owned_trip
from app.core.database import get_db
from app.models.db_models import Expense, User
from app.schemas.schemas import BudgetConfigRequest, ExpenseCreateRequest, ExpenseUpdateRequest
from app.services.hindsight_service import hindsight_service

router = APIRouter(tags=["Budget & Expenses"])


def _serialize_expense(e: Expense) -> dict:
    return {
        "id": e.id,
        "trip_id": e.trip_id,
        "category": e.category,
        "title": e.title,
        "estimated_amount": e.estimated_amount,
        "actual_amount": e.actual_amount,
        "paid_by": e.paid_by,
        "is_shared": bool(True if e.is_shared is None else e.is_shared),
        "split_count": int(e.split_count or 1),
        "notes": e.notes,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


def _budget_payload(db: Session, trip) -> dict:
    expenses = (
        db.query(Expense)
        .filter(Expense.trip_id == trip.id)
        .order_by(Expense.created_at.desc())
        .all()
    )
    mode_hint = (trip.recommended_transport or {}).get("mode", "train")
    summary = budget_agent.summarize_expenses(
        trip_budget=trip.total_budget,
        travellers=trip.travellers_count,
        budget_breakdown=trip.budget_breakdown or {},
        expenses=expenses,
        mode_hint=mode_hint,
    )
    return {
        "trip_id": trip.id,
        "trip_title": trip.title,
        "travellers_count": trip.travellers_count,
        "days": trip.days,
        "is_multi_destination": bool(getattr(trip, "is_multi_destination", False)),
        "per_destination_costs": (trip.budget_breakdown or {}).get("per_destination_costs", []),
        "intercity_transport_total": (trip.budget_breakdown or {}).get("intercity_transport_total", 0),
        "daily_average_spend": round(float(summary.get("total_estimated") or 0) / max(1, trip.days), 2),
        "summary": summary,
        "expenses": [_serialize_expense(e) for e in expenses],
    }


@router.get("/api/trips/{trip_id}/budget")
def get_trip_budget(
    trip_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    return _budget_payload(db, trip)


@router.put("/api/trips/{trip_id}/budget-config")
def update_budget_config(
    trip_id: int,
    payload: BudgetConfigRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    if payload.total_budget is not None:
        trip.total_budget = float(payload.total_budget)
        trip.budget_per_person = round(float(payload.total_budget) / max(1, trip.travellers_count), 2)

    bb = dict(trip.budget_breakdown or {})
    custom = dict(bb.get("custom_category_budgets") or {})
    cats = dict(bb.get("categories") or {})
    for k, v in payload.category_budgets.items():
        if v >= 0:
            custom[k] = float(v)
            cats[k] = float(v)
    bb["custom_category_budgets"] = custom
    bb["categories"] = cats
    bb["total_budget"] = trip.total_budget
    trip.budget_breakdown = bb
    db.commit()
    db.refresh(trip)
    return _budget_payload(db, trip)


@router.post("/api/trips/{trip_id}/expenses", status_code=status.HTTP_201_CREATED)
def add_trip_expense(
    trip_id: int,
    payload: ExpenseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)

    planned_cats = (trip.budget_breakdown or {}).get("categories") or {}
    est_amt = payload.estimated_amount
    if est_amt == 0 and payload.category in planned_cats:
        est_amt = float(planned_cats[payload.category])

    exp = Expense(
        trip_id=trip.id,
        user_id=current_user.id,
        category=payload.category,
        title=payload.title.strip(),
        estimated_amount=est_amt,
        actual_amount=payload.actual_amount,
        paid_by=payload.paid_by.strip(),
        is_shared=payload.is_shared,
        split_count=payload.split_count,
        notes=payload.notes,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)

    # Automatic Hindsight learning when category spending materially exceeds planned allocation
    retained_memory = None
    all_cat_expenses = (
        db.query(Expense)
        .filter(Expense.trip_id == trip.id, Expense.category == payload.category)
        .all()
    )
    cat_actual_total = sum(e.actual_amount for e in all_cat_expenses)
    cat_planned = float(planned_cats.get(payload.category, est_amt))

    if cat_planned > 0 and cat_actual_total > cat_planned * 1.15:
        pct_over = round(((cat_actual_total - cat_planned) / cat_planned) * 100)
        msg = (
            f"On trip {trip.origin} to {trip.destination}, actual {payload.category.replace('_', ' ')} "
            f"expenses (₹{int(cat_actual_total):,}) exceeded the estimate (₹{int(cat_planned):,}) by {pct_over}%."
        )
        retained_memory = hindsight_service.retain(
            db=db,
            user_id=current_user.id,
            content=msg,
            memory_type="observation",
            context="expense_variance",
            tags=[payload.category, "budget_overrun", trip.destination.lower()],
            confidence_type="observed",
            metadata={"trip_id": str(trip.id), "category": payload.category},
            trip_id=trip.id,
            source_experience=f"Expense variance on {trip.origin} → {trip.destination}",
            respect_privacy=True,
        )

    res = _budget_payload(db, trip)
    return {
        "expense": _serialize_expense(exp),
        "summary": res["summary"],
        "expenses": res["expenses"],
        "retained_memory": retained_memory,
    }


@router.put("/api/expenses/{expense_id}")
def update_expense(
    expense_id: int,
    payload: ExpenseUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense entry not found.")
    trip = get_owned_trip(db, exp.trip_id, current_user.id)

    for f in ("category", "title", "estimated_amount", "actual_amount", "paid_by", "is_shared", "split_count", "notes"):
        val = getattr(payload, f)
        if val is not None:
            setattr(exp, f, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(exp)
    res = _budget_payload(db, trip)
    return {
        "expense": _serialize_expense(exp),
        "summary": res["summary"],
        "expenses": res["expenses"],
    }


@router.delete("/api/expenses/{expense_id}")
def delete_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense entry not found.")
    trip = get_owned_trip(db, exp.trip_id, current_user.id)
    db.delete(exp)
    db.commit()
    res = _budget_payload(db, trip)
    return {
        "deleted": True,
        "expense_id": expense_id,
        "summary": res["summary"],
        "expenses": res["expenses"],
    }

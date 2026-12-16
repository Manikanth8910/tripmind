import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.destination_agent import destination_agent
from app.agents.group_agent import group_agent
from app.agents.orchestrator import orchestrator
from app.api.deps import get_current_user
from app.api.trips import _serialize_trip
from app.core.database import get_db
from app.models.db_models import (
    GroupExpense,
    GroupMember,
    GroupTrip,
    GroupVote,
    ItineraryItem,
    MemoryRecord,
    Trip,
    User,
)
from app.schemas.schemas import (
    GroupCreateRequest,
    GroupExpenseCreateRequest,
    GroupJoinRequest,
    GroupMemberInput,
    GroupMemberUpdate,
    GroupVoteRequest,
)
from app.services.travel_search_service import travel_search_service

router = APIRouter(tags=["Group Travel Intelligence"])


def _generate_invite_code(db: Session) -> str:
    for _ in range(8):
        code = f"TM-{secrets.token_hex(3).upper()}"
        if not db.query(GroupTrip).filter(GroupTrip.invite_code == code).first():
            return code
    return f"TM-{secrets.token_hex(4).upper()}"


def _ensure_invite_code(db: Session, group: GroupTrip) -> str:
    if not group.invite_code:
        group.invite_code = _generate_invite_code(db)
        db.commit()
    return group.invite_code


def _get_accessible_group(db: Session, group_id: int, user: User) -> GroupTrip:
    group = db.query(GroupTrip).filter(GroupTrip.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group trip not found.")
    is_member = any(m.user_id == user.id for m in group.members)
    if group.owner_id != user.id and not is_member:
        raise HTTPException(status_code=403, detail="Access denied: you are not a member of this group trip.")
    return group


def _is_group_admin(group: GroupTrip, user: User) -> bool:
    if group.owner_id == user.id:
        return True
    return any(m.user_id == user.id and (m.role or "").lower() == "admin" for m in group.members)


def _require_group_admin(group: GroupTrip, user: User) -> None:
    if not _is_group_admin(group, user):
        raise HTTPException(status_code=403, detail="Group administrator permission required for this action.")


def _anonymized_hindsight_traits(db: Session, group: GroupTrip) -> list[str]:
    """Derive privacy-safe aggregate behavioural cues across opted-in linked members without exposing raw memories."""
    member_user_ids = {group.owner_id} | {m.user_id for m in group.members if m.user_id is not None}
    traits: list[str] = []
    train_count = 0
    nature_count = 0
    direct_count = 0
    for uid in member_user_ids:
        u = db.query(User).filter(User.id == uid).first()
        if not u or (u.profile and u.profile.personalization_enabled is False):
            continue
        mems = (
            db.query(MemoryRecord)
            .filter(MemoryRecord.user_id == uid, MemoryRecord.is_dismissed == False)
            .limit(8)
            .all()
        )
        txt = " ".join(m.content.lower() for m in mems)
        if "train" in txt or "rail" in txt:
            train_count += 1
        if any(k in txt for k in ("nature", "mountain", "beach", "forest")):
            nature_count += 1
        if "direct" in txt or "transfer" in txt:
            direct_count += 1
    if train_count:
        traits.append(f"{train_count} member(s) historically lean toward value rail travel")
    if nature_count:
        traits.append(f"{nature_count} member(s) have scenic/nature destination affinity")
    if direct_count:
        traits.append(f"{direct_count} member(s) value low-transfer direct routes")
    return traits


def _serialize_group(db: Session, group: GroupTrip, user: User) -> dict:
    invite_code = _ensure_invite_code(db, group)
    vote_counts: dict[str, list[str]] = {}
    for v in group.votes:
        vote_counts.setdefault(v.option_id, []).append(v.member_name)

    members_list = [
        {
            "id": m.id,
            "user_id": m.user_id,
            "role": m.role or "member",
            "name": m.name,
            "individual_budget": m.individual_budget,
            "preferred_transport": getattr(m, "preferred_transport", "train") or "train",
            "interests": m.interests or [],
            "accommodation_preference": m.accommodation_preference,
            "comfort_requirement": m.comfort_requirement,
            "preferred_activities": m.preferred_activities or [],
        }
        for m in group.members
    ]

    analysis = dict(group.analysis_result or {})
    feasible_pp = float(
        (analysis.get("budget_summary") or {}).get("feasible_shared_budget", 15000.0)
    )
    ledger = group_agent.calculate_group_budget_ledger(
        members=members_list,
        expenses=list(group.group_expenses or []),
        feasible_shared_budget_pp=feasible_pp,
    )

    return {
        "id": group.id,
        "owner_id": group.owner_id,
        "is_admin": _is_group_admin(group, user),
        "invite_code": invite_code,
        "invite_link": f"/groups?join={invite_code}",
        "name": group.name,
        "origin": group.origin,
        "destination": group.destination,
        "days": group.days,
        "trip_id": group.trip_id,
        "members": members_list,
        "analysis_result": analysis,
        "compromise_options": group.compromise_options or [],
        "recommended_destinations": group.recommended_destinations or [],
        "selected_transport_option": group.selected_transport_option or {},
        "votes": vote_counts,
        "budget_ledger": ledger,
        "expenses": [
            {
                "id": e.id,
                "title": e.title,
                "category": e.category,
                "amount": e.amount,
                "paid_by_member": e.paid_by_member,
                "split_type": e.split_type,
                "participants": e.participants or [],
                "notes": e.notes,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in sorted(group.group_expenses or [], key=lambda x: x.id, reverse=True)
        ],
        "created_at": group.created_at.isoformat() if group.created_at else None,
    }


def _recompute_group_analysis(db: Session, group: GroupTrip) -> None:
    member_dicts = [
        {
            "name": m.name,
            "individual_budget": m.individual_budget,
            "preferred_transport": getattr(m, "preferred_transport", "train") or "train",
            "interests": m.interests or [],
            "accommodation_preference": m.accommodation_preference,
            "comfort_requirement": m.comfort_requirement,
            "preferred_activities": m.preferred_activities or [],
        }
        for m in group.members
    ]
    safe_traits = _anonymized_hindsight_traits(db, group)
    analysis = group_agent.analyze_group(
        destination=group.destination,
        days=group.days,
        members=member_dicts,
        privacy_safe_traits=safe_traits,
    )
    feasible_pp = float((analysis.get("budget_summary") or {}).get("feasible_shared_budget", 15000.0))

    # Recommend top 3 group destinations without exposing individual private Hindsight records
    rec_dest = destination_agent.recommend_destinations(
        db=db,
        user=None,
        origin=group.origin,
        budget_per_person=feasible_pp,
        travellers_count=max(1, len(member_dicts)),
        days=group.days,
    )
    top_dests = [
        {
            "name": d["name"],
            "state": d["state"],
            "estimated_per_person_budget_inr": d["estimated_per_person_budget_inr"],
            "recommendation_reason": d["recommendation_reason"],
            "categories": d["categories"][:3],
        }
        for d in rec_dest.get("destinations", [])[:3]
    ]

    # Recommend transport options matching group size
    dep_date = (datetime.now(timezone.utc).date() + timedelta(days=21)).strftime("%Y-%m-%d")
    try:
        tr_search = travel_search_service.search_combined(
            db=db,
            user_id=None,
            origin=group.origin,
            destination=group.destination,
            departure_date=dep_date,
            adults=max(1, len(member_dicts)),
            max_budget=feasible_pp * max(1, len(member_dicts)),
        )
        best_train = (tr_search.get("trains") or [None])[0]
        best_flight = (tr_search.get("flights") or [None])[0]
        analysis["recommended_transport"] = {
            "consensus_mode": analysis.get("preferred_transport_consensus", "train"),
            "train": best_train,
            "flight": best_flight,
        }
    except Exception:
        analysis["recommended_transport"] = {"consensus_mode": analysis.get("preferred_transport_consensus", "train")}

    group.analysis_result = analysis
    group.compromise_options = analysis.get("compromise_options", [])
    group.recommended_destinations = top_dests
    db.commit()
    db.refresh(group)


@router.post("/api/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = GroupTrip(
        owner_id=current_user.id,
        trip_id=payload.trip_id,
        invite_code=_generate_invite_code(db),
        name=payload.name.strip(),
        origin=payload.origin.strip(),
        destination=payload.destination.strip(),
        days=payload.days,
    )
    db.add(group)
    db.flush()

    for idx, m in enumerate(payload.members):
        is_creator_slot = idx == 0 and m.name.strip().lower() == current_user.name.strip().lower()
        db.add(
            GroupMember(
                group_id=group.id,
                user_id=current_user.id if is_creator_slot else None,
                role="admin" if (idx == 0 or m.role == "admin") else "member",
                name=m.name.strip(),
                individual_budget=m.individual_budget,
                preferred_transport=m.preferred_transport,
                interests=m.interests,
                accommodation_preference=m.accommodation_preference,
                comfort_requirement=m.comfort_requirement,
                preferred_activities=m.preferred_activities,
            )
        )
    if not payload.members:
        prof = current_user.profile
        db.add(
            GroupMember(
                group_id=group.id,
                user_id=current_user.id,
                role="admin",
                name=current_user.name,
                individual_budget=float(prof.default_budget_inr if prof and prof.default_budget_inr else 15000.0),
                preferred_transport=(prof.preferred_transportation if prof else "train") or "train",
                interests=list((prof.interests if prof else []) or ["Nature"]),
                accommodation_preference=(prof.accommodation_preference if prof else "balanced") or "balanced",
                comfort_requirement=(prof.budget_preference if prof else "moderate") or "moderate",
                preferred_activities=[],
            )
        )

    db.commit()
    db.refresh(group)
    _recompute_group_analysis(db, group)
    return _serialize_group(db, group, current_user)


@router.get("/api/groups")
def list_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    all_groups = db.query(GroupTrip).order_by(GroupTrip.created_at.desc()).all()
    accessible = [
        g
        for g in all_groups
        if g.owner_id == current_user.id or any(m.user_id == current_user.id for m in g.members)
    ]
    return {"groups": [_serialize_group(db, g, current_user) for g in accessible]}


@router.post("/api/groups/join")
def join_group_by_code(
    payload: GroupJoinRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = payload.invite_code.strip().upper()
    group = db.query(GroupTrip).filter(GroupTrip.invite_code == code).first()
    if not group:
        raise HTTPException(status_code=404, detail="Invalid or expired invitation code.")

    already = next((m for m in group.members if m.user_id == current_user.id), None)
    if not already and group.owner_id != current_user.id:
        db.add(
            GroupMember(
                group_id=group.id,
                user_id=current_user.id,
                role="member",
                name=current_user.name,
                individual_budget=payload.individual_budget,
                preferred_transport=payload.preferred_transport,
                interests=payload.interests,
                accommodation_preference=payload.accommodation_preference,
                comfort_requirement=payload.comfort_requirement,
                preferred_activities=payload.preferred_activities,
            )
        )
        db.commit()
        db.refresh(group)
        _recompute_group_analysis(db, group)

    return _serialize_group(db, group, current_user)


@router.get("/api/groups/{group_id}")
def get_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    return _serialize_group(db, group, current_user)


@router.post("/api/groups/{group_id}/members", status_code=status.HTTP_201_CREATED)
def add_group_member(
    group_id: int,
    payload: GroupMemberInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    _require_group_admin(group, current_user)

    member = GroupMember(
        group_id=group.id,
        role=payload.role,
        name=payload.name.strip(),
        individual_budget=payload.individual_budget,
        preferred_transport=payload.preferred_transport,
        interests=payload.interests,
        accommodation_preference=payload.accommodation_preference,
        comfort_requirement=payload.comfort_requirement,
        preferred_activities=payload.preferred_activities,
    )
    db.add(member)
    db.commit()
    db.refresh(group)
    _recompute_group_analysis(db, group)
    return _serialize_group(db, group, current_user)


@router.patch("/api/groups/{group_id}/members/{member_id}")
def update_group_member(
    group_id: int,
    member_id: int,
    payload: GroupMemberUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    _require_group_admin(group, current_user)
    member = db.query(GroupMember).filter(GroupMember.id == member_id, GroupMember.group_id == group.id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Group member not found.")

    for f in ("role", "individual_budget", "preferred_transport", "accommodation_preference", "comfort_requirement"):
        val = getattr(payload, f)
        if val is not None:
            setattr(member, f, val)
    db.commit()
    db.refresh(group)
    _recompute_group_analysis(db, group)
    return _serialize_group(db, group, current_user)


@router.delete("/api/groups/{group_id}/members/{member_id}")
def remove_group_member(
    group_id: int,
    member_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    _require_group_admin(group, current_user)
    member = db.query(GroupMember).filter(GroupMember.id == member_id, GroupMember.group_id == group.id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Group member not found.")
    db.delete(member)
    db.commit()
    db.refresh(group)
    _recompute_group_analysis(db, group)
    return _serialize_group(db, group, current_user)


@router.get("/api/groups/{group_id}/preferences")
def get_group_preferences(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    _recompute_group_analysis(db, group)
    return _serialize_group(db, group, current_user)


@router.post("/api/groups/{group_id}/vote")
def vote_group_option(
    group_id: int,
    payload: GroupVoteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)

    existing = (
        db.query(GroupVote)
        .filter(
            GroupVote.group_id == group.id,
            GroupVote.member_name == payload.member_name.strip(),
        )
        .first()
    )
    if existing:
        existing.option_id = payload.option_id
    else:
        db.add(
            GroupVote(
                group_id=group.id,
                member_name=payload.member_name.strip(),
                option_id=payload.option_id,
            )
        )
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group, current_user)


@router.post("/api/groups/{group_id}/expenses", status_code=status.HTTP_201_CREATED)
def add_group_expense(
    group_id: int,
    payload: GroupExpenseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    exp = GroupExpense(
        group_id=group.id,
        title=payload.title.strip(),
        category=payload.category,
        amount=payload.amount,
        paid_by_member=payload.paid_by_member.strip(),
        split_type=payload.split_type,
        participants=payload.participants,
        notes=payload.notes,
    )
    db.add(exp)
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group, current_user)


@router.delete("/api/groups/{group_id}/expenses/{expense_id}")
def delete_group_expense(
    group_id: int,
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    exp = (
        db.query(GroupExpense)
        .filter(GroupExpense.id == expense_id, GroupExpense.group_id == group.id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=404, detail="Group expense not found.")
    db.delete(exp)
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group, current_user)


@router.post("/api/groups/{group_id}/create-trip", status_code=status.HTTP_201_CREATED)
def create_trip_for_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    _require_group_admin(group, current_user)
    analysis = group.analysis_result or {}
    feasible_pp = float((analysis.get("budget_summary") or {}).get("feasible_shared_budget", 15000.0))
    travellers = max(1, len(group.members))
    common_ints = list(analysis.get("common_interests") or ["Nature", "Sightseeing"])
    tr_mode = analysis.get("preferred_transport_consensus", "train")
    if tr_mode not in {"train", "flight"}:
        tr_mode = "train"
    rec_tr = (analysis.get("recommended_transport") or {}).get(tr_mode)
    start_date = (datetime.now(timezone.utc).date() + timedelta(days=21)).strftime("%Y-%m-%d")

    plan = orchestrator.plan_trip(
        db=db,
        user_id=current_user.id,
        origin=group.origin,
        destination=group.destination,
        start_date=start_date,
        days=group.days,
        travellers_count=travellers,
        budget_per_person=feasible_pp,
        total_budget=round(feasible_pp * travellers, 2),
        transportation_preference=tr_mode,
        accommodation_preference="balanced",
        interests=common_ints,
        travel_pace="moderate",
        selected_tier="balanced",
        use_hindsight=False,
        selected_transport_option=rec_tr,
    )

    trip = Trip(
        user_id=current_user.id,
        title=f"{group.name}: {group.origin} → {group.destination}",
        origin=group.origin,
        destination=group.destination,
        start_date=start_date,
        end_date=plan["end_date"],
        days=group.days,
        travellers_count=travellers,
        budget_per_person=feasible_pp,
        total_budget=plan["total_budget"],
        transportation_preference=tr_mode,
        accommodation_preference="balanced",
        interests=common_ints,
        travel_pace="moderate",
        status="planned",
        selected_tier="balanced",
        plan_variants=plan["plan_variants"],
        recommended_transport=plan["recommended_transport"],
        recommended_accommodation=plan["recommended_accommodation"],
        budget_breakdown=plan["budget_breakdown"],
        reality_check=plan["reality_check"],
        memory_influence=plan["memory_influence"],
        reasoning_summary=f"Balanced group itinerary generated for {travellers} members ({group.name}). " + plan["reasoning_summary"],
    )
    db.add(trip)
    db.flush()

    for idx, item_data in enumerate(plan["itinerary_items"]):
        db.add(
            ItineraryItem(
                trip_id=trip.id,
                day_number=item_data["day_number"],
                order_index=item_data.get("order_index", idx),
                title=item_data["title"],
                category=item_data.get("category", "attraction"),
                location_name=item_data.get("location_name", ""),
                latitude=item_data.get("latitude"),
                longitude=item_data.get("longitude"),
                start_time=item_data.get("start_time", "09:00"),
                end_time=item_data.get("end_time", "11:00"),
                opening_hours=item_data.get("opening_hours", "08:00-18:00"),
                duration_mins=item_data.get("duration_mins", 90),
                distance_from_prev_km=item_data.get("distance_from_prev_km", 0.0),
                travel_duration_mins=item_data.get("travel_duration_mins", 15),
                transport_suggestion=item_data.get("transport_suggestion", "Local taxi / auto"),
                estimated_cost=item_data.get("estimated_cost", 0.0),
                info_url=item_data.get("info_url"),
                notes=item_data.get("notes", ""),
            )
        )

    group.trip_id = trip.id
    db.commit()
    db.refresh(trip)
    return {
        "trip": _serialize_trip(trip),
        "group_id": group.id,
    }

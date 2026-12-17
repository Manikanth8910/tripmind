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
    GroupCreateTripRequest,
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

    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Participant name cannot be empty.")
    if any(m.name.strip().lower() == clean_name.lower() for m in group.members):
        raise HTTPException(status_code=400, detail=f"Participant '{clean_name}' is already in the group.")

    member = GroupMember(
        group_id=group.id,
        role=payload.role,
        name=clean_name,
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


def _find_group_member(group, raw_name: str):
    target = (raw_name or "").strip().lower()
    if not target:
        return None
    for m in group.members:
        if m.name.strip().lower() == target:
            return m
    return None


def _pick_compromise_for_trip(group, explicit_option_id: str | None) -> tuple[str, str, str, float, str]:
    analysis = group.analysis_result or {}
    summary = analysis.get("budget_summary") or {}
    feasible_pp = float(summary.get("feasible_shared_budget", 15000.0))
    min_pp = float(summary.get("min_individual_budget", feasible_pp))
    avg_pp = float(summary.get("average_budget", feasible_pp))

    option_configs = {
        "opt_split_harmony": ("Split-Morning Harmony Plan", "balanced", feasible_pp, "balanced"),
        "opt_budget_anchor": ("Strict-Budget Anchor Plan", "budget", min_pp, "budget"),
        "opt_comfort_central": ("Central Comfort & Zero-Friction Plan", "comfort", avg_pp, "comfort"),
    }
    valid_ids = {o.get("option_id") for o in (group.compromise_options or []) if o.get("option_id")}
    if not valid_ids:
        valid_ids = set(option_configs.keys())

    chosen_id = None
    if explicit_option_id:
        clean_opt = explicit_option_id.strip()
        if clean_opt not in valid_ids:
            raise HTTPException(status_code=400, detail="Invalid compromise option selected.")
        chosen_id = clean_opt
    else:
        vote_counts: dict[str, int] = {}
        for v in group.votes:
            if v.option_id in valid_ids:
                vote_counts[v.option_id] = vote_counts.get(v.option_id, 0) + 1
        if vote_counts:
            priority = {"opt_split_harmony": 3, "opt_budget_anchor": 2, "opt_comfort_central": 1}
            chosen_id = max(
                vote_counts.keys(),
                key=lambda oid: (vote_counts[oid], priority.get(oid, 0)),
            )
        else:
            chosen_id = "opt_split_harmony"

    title, tier, budget_pp, accomm = option_configs.get(
        chosen_id,
        option_configs["opt_split_harmony"],
    )
    return chosen_id, title, tier, max(500.0, round(budget_pp, 2)), accomm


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

    if payload.role == "member" and (member.role or "member") == "admin":
        if member.user_id and member.user_id == group.owner_id:
            raise HTTPException(status_code=400, detail="Group creator must remain an admin.")
        admin_count = sum(1 for m in group.members if (m.role or "member") == "admin")
        if admin_count <= 1:
            raise HTTPException(status_code=400, detail="Group must retain at least one admin.")

    if payload.name is not None:
        new_name = payload.name.strip()
        old_name = member.name
        if new_name.lower() != old_name.strip().lower():
            if any(m.id != member.id and m.name.strip().lower() == new_name.lower() for m in group.members):
                raise HTTPException(status_code=400, detail=f"Participant '{new_name}' is already in the group.")
            member.name = new_name
            for vote in group.votes:
                if vote.member_name.strip().lower() == old_name.strip().lower():
                    vote.member_name = new_name
            for exp in group.group_expenses:
                if exp.paid_by_member.strip().lower() == old_name.strip().lower():
                    exp.paid_by_member = new_name
                if exp.participants:
                    exp.participants = [
                        new_name if str(p).strip().lower() == old_name.strip().lower() else p
                        for p in exp.participants
                    ]

    for f in ("role", "individual_budget", "preferred_transport", "accommodation_preference", "comfort_requirement", "interests"):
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
    if len(group.members) <= 1:
        raise HTTPException(status_code=400, detail="A group trip must keep at least one participant.")
    if member.user_id and member.user_id == group.owner_id:
        raise HTTPException(status_code=400, detail="Cannot remove the group creator.")
    if (member.role or "member") == "admin":
        remaining_admins = sum(
            1 for m in group.members if m.id != member.id and (m.role or "member") == "admin"
        )
        if remaining_admins == 0:
            raise HTTPException(status_code=400, detail="Promote another member to admin before removing the only admin.")

    target_lower = member.name.strip().lower()
    for exp in group.group_expenses:
        in_payer = exp.paid_by_member.strip().lower() == target_lower
        exp_parts = exp.participants or []
        in_shared_all = exp.split_type == "shared" and len(exp_parts) == 0
        in_participants = any(str(p).strip().lower() == target_lower for p in exp_parts)
        if in_payer or in_participants or in_shared_all:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot remove {member.name} while they appear on recorded group expenses. Delete those expenses first.",
            )

    for vote in list(group.votes):
        if vote.member_name.strip().lower() == target_lower:
            db.delete(vote)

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

    member_obj = _find_group_member(group, payload.member_name)
    if not member_obj:
        raise HTTPException(status_code=400, detail=f"Voter '{payload.member_name}' is not a member of this group.")
    if not _is_group_admin(group, current_user) and member_obj.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only cast or change your own vote.")

    valid_options = {o.get("option_id") for o in (group.compromise_options or []) if o.get("option_id")}
    if valid_options and payload.option_id not in valid_options:
        raise HTTPException(status_code=400, detail="Invalid compromise option.")

    existing = (
        db.query(GroupVote)
        .filter(
            GroupVote.group_id == group.id,
            GroupVote.member_name == member_obj.name,
        )
        .first()
    )
    if existing:
        existing.option_id = payload.option_id
    else:
        db.add(
            GroupVote(
                group_id=group.id,
                member_name=member_obj.name,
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
    payer_member = _find_group_member(group, payload.paid_by_member)
    if not payer_member:
        raise HTTPException(status_code=400, detail=f"Payer '{payload.paid_by_member}' is not a member of this group.")

    canon_participants: list[str] = []
    for raw_p in (payload.participants or []):
        matched = _find_group_member(group, raw_p)
        if not matched:
            raise HTTPException(status_code=400, detail=f"Participant '{raw_p}' is not a member of this group.")
        if matched.name not in canon_participants:
            canon_participants.append(matched.name)

    if payload.split_type == "individual" and not canon_participants:
        canon_participants = [payer_member.name]

    exp = GroupExpense(
        group_id=group.id,
        title=payload.title.strip(),
        category=payload.category,
        amount=payload.amount,
        paid_by_member=payer_member.name,
        split_type=payload.split_type,
        participants=canon_participants,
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
    payload: GroupCreateTripRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _get_accessible_group(db, group_id, current_user)
    _require_group_admin(group, current_user)
    analysis = group.analysis_result or {}
    opt_id, opt_title, selected_tier, budget_pp, accomm_pref = _pick_compromise_for_trip(
        group, payload.option_id if payload else None
    )
    travellers = max(1, len(group.members))
    common_ints = list(analysis.get("common_interests") or ["Nature", "Sightseeing"])
    tr_mode = analysis.get("preferred_transport_consensus", "train")
    if tr_mode not in {"train", "flight"}:
        tr_mode = "train"
    rec_tr = (analysis.get("recommended_transport") or {}).get(tr_mode)
    start_date = (
        payload.start_date
        if payload and payload.start_date
        else (datetime.now(timezone.utc).date() + timedelta(days=21)).strftime("%Y-%m-%d")
    )

    plan = orchestrator.plan_trip(
        db=db,
        user_id=current_user.id,
        origin=group.origin,
        destination=group.destination,
        start_date=start_date,
        days=group.days,
        travellers_count=travellers,
        budget_per_person=budget_pp,
        total_budget=round(budget_pp * travellers, 2),
        transportation_preference=tr_mode,
        accommodation_preference=accomm_pref,
        interests=common_ints,
        travel_pace="moderate",
        selected_tier=selected_tier,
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
        budget_per_person=budget_pp,
        total_budget=plan["total_budget"],
        transportation_preference=tr_mode,
        accommodation_preference=accomm_pref,
        interests=common_ints,
        travel_pace="moderate",
        status="planned",
        selected_tier=selected_tier,
        plan_variants=plan["plan_variants"],
        recommended_transport=plan["recommended_transport"],
        recommended_accommodation=plan["recommended_accommodation"],
        budget_breakdown=plan["budget_breakdown"],
        reality_check=plan["reality_check"],
        memory_influence=plan["memory_influence"],
        reasoning_summary=(
            f"Group itinerary generated from '{opt_title}' for {travellers} members ({group.name}). "
            + plan["reasoning_summary"]
        ),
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
    db.refresh(group)
    return {
        "trip": _serialize_trip(trip),
        "group_id": group.id,
        "selected_option": opt_id,
        "group": _serialize_group(db, group, current_user),
    }

import asyncio
import concurrent.futures
import hashlib
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from hindsight_client import Hindsight
from hindsight_client.hindsight_client import _run_async as _hs_run_async
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.db_models import (
    Expense,
    LearningEvent,
    MemoryRecord,
    SelectedJourney,
    TravelFeedback,
    TravelProfile,
    TravelSearch,
    Trip,
    User,
)

logger = logging.getLogger("tripmind.hindsight")
settings = get_settings()

_CATEGORY_LABELS = {
    "experience": "Journey Experience",
    "preference": "Learned Preference",
    "observation": "Behavioural Pattern",
    "recovery": "Disruption Recovery",
}

_SENSITIVE_PATTERNS = re.compile(r"(api[_-]?key|secret|password|token\s*=|bearer\s+[A-Za-z0-9._-]+)", re.I)


def _sanitize_text(text: str) -> str:
    if not text:
        return ""
    return _SENSITIVE_PATTERNS.sub("[redacted]", text).strip()


def _content_hash(user_id: int, content: str) -> str:
    norm = re.sub(r"\s+", " ", content.strip().lower())
    return hashlib.sha256(f"{user_id}:{norm}".encode("utf-8")).hexdigest()


def _run_safely(fn: Callable[[], Any]) -> Any:
    """Run sync Hindsight SDK calls safely whether or not an asyncio loop is active in this thread."""
    try:
        asyncio.get_running_loop()
        loop_running = True
    except RuntimeError:
        loop_running = False

    if not loop_running:
        return fn()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(fn).result(timeout=25.0)


def _infer_category_label(memory_type: str, context: str, tags: list[str]) -> str:
    ctx = (context or "").lower()
    if "feedback" in ctx or "feedback" in tags:
        return "Traveller Feedback"
    if "budget" in ctx or "expense" in ctx or "budget" in tags:
        return "Budget & Spending"
    if "recovery" in ctx or memory_type == "recovery":
        return "Disruption Recovery"
    if "selection" in ctx or "journey" in ctx:
        return "Journey Selection"
    if "rejected" in ctx:
        return "Alternative Comparison"
    return _CATEGORY_LABELS.get(memory_type, "Travel Experience")


def _extract_budget_ceiling(texts: list[str]) -> Optional[float]:
    ceilings: list[float] = []
    for t in texts:
        for m in re.finditer(r"(?:below|under|max(?:imum)?|ceiling|<=)\s*(?:₹|inr|rs\.?)?\s*([\d,]{3,7})", t, re.I):
            try:
                val = float(m.group(1).replace(",", ""))
                if 300 <= val <= 500000:
                    ceilings.append(val)
            except ValueError:
                pass
    if not ceilings:
        return None
    return round(min(ceilings), 2)


class HindsightMemoryService:
    """Adapter around official `hindsight-client` (`Hindsight`) with strict user isolation,
    duplicate detection, honest connectivity/error reporting, and structured learning insights."""

    def __init__(self) -> None:
        self._last_error: Optional[str] = None
        self._last_live_check_ok: Optional[bool] = None
        self._last_live_check_at: Optional[str] = None
        self._ensured_banks: set[str] = set()

    def bank_id_for_user(self, user_id: int) -> str:
        return f"tripmind_user_{user_id}"

    def _ensure_bank(self, client: Any, bank_id: str, user_id: int, force: bool = False) -> None:
        if not force and bank_id in self._ensured_banks:
            return
        client.create_bank(
            bank_id=bank_id,
            name=f"TripMind Traveller {user_id}",
            reflect_mission=(
                "Learn personal travel preferences, budget sensitivities, transport trade-offs, "
                "preferred departure windows, and recovery behaviour with clear evidence."
            ),
        )
        self._ensured_banks.add(bank_id)

    @staticmethod
    def _normalize_stem(text: str) -> str:
        base = (text or "").split(" | When:")[0].split(" | Involving:")[0]
        base = re.sub(r"[^a-z0-9\s]", " ", base.lower())
        return re.sub(r"\s+", " ", base).strip()

    def _get_live_client(self) -> Optional[Hindsight]:
        if not settings.HINDSIGHT_API_KEY or not settings.HINDSIGHT_BASE_URL:
            return None
        try:
            return Hindsight(
                base_url=settings.HINDSIGHT_BASE_URL,
                api_key=settings.HINDSIGHT_API_KEY,
                timeout=15.0,
                max_attempts=2,
            )
        except Exception as exc:
            self._last_error = str(exc)
            logger.warning("Failed to initialize Hindsight client: %s", exc)
            return None

    def _close_client(self, client: Any) -> None:
        if client is not None and hasattr(client, "close"):
            try:
                client.close()
            except Exception:
                pass

    def _user_personalization_enabled(self, db: Session, user_id: int) -> bool:
        prof = db.query(TravelProfile).filter(TravelProfile.user_id == user_id).first()
        if prof is None or prof.personalization_enabled is None:
            return True
        return bool(prof.personalization_enabled)

    def get_status(self, verify_live: bool = False) -> dict[str, Any]:
        configured = bool(settings.HINDSIGHT_API_KEY and settings.HINDSIGHT_BASE_URL)
        live_version = None
        if verify_live and configured:
            client = self._get_live_client()
            if client is not None:
                try:
                    ver = _run_safely(lambda: client.get_version())
                    live_version = getattr(ver, "api_version", None)
                    self._last_live_check_ok = True
                    self._last_error = None
                    self._last_live_check_at = datetime.now(timezone.utc).isoformat()
                except Exception as exc:
                    self._last_live_check_ok = False
                    self._last_error = str(exc)
                    self._last_live_check_at = datetime.now(timezone.utc).isoformat()
                finally:
                    self._close_client(client)

        is_live_flag = bool(configured and self._last_live_check_ok is not False and self._last_error is None)
        notice_msg = (
            f"Connected to Hindsight Cloud ({settings.HINDSIGHT_BASE_URL}) with per-user memory banks."
            if is_live_flag
            else (
                f"Hindsight API error ({self._last_error}); operating with local SQLite memory fallback."
                if self._last_error
                else "Operating in structured local demo memory mode (configure HINDSIGHT_API_KEY to enable cloud memory sync)."
            )
        )
        return {
            "mode": settings.hindsight_mode,
            "is_live": is_live_flag,
            "configured": configured,
            "live_connected": is_live_flag,
            "notice": notice_msg,
            "last_live_check_ok": self._last_live_check_ok,
            "last_live_check_at": self._last_live_check_at,
            "api_version": live_version,
            "base_url": settings.HINDSIGHT_BASE_URL if configured else None,
            "last_error": self._last_error,
        }

    def retain(
        self,
        db: Session,
        user_id: int,
        content: str,
        memory_type: str = "experience",
        context: str = "trip_learning",
        tags: Optional[list[str]] = None,
        confidence_type: str = "observed",
        metadata: Optional[dict[str, Any]] = None,
        trip_id: Optional[int] = None,
        source_experience: Optional[str] = None,
        confidence_score: Optional[float] = None,
        respect_privacy: bool = False,
        allow_duplicate: bool = False,
    ) -> dict[str, Any]:
        clean_content = _sanitize_text(content)
        bank_id = self.bank_id_for_user(user_id)
        norm_tags = [str(t).strip().lower() for t in (tags or []) if str(t).strip()]

        if respect_privacy and not self._user_personalization_enabled(db, user_id):
            return {
                "skipped": True,
                "reason": "personalization_disabled",
                "bank_id": bank_id,
                "source_mode": "personalization_disabled",
                "synced_to_hindsight": False,
                "message": "Personalisation is disabled in privacy settings; memory was not retained.",
            }

        c_hash = _content_hash(user_id, clean_content)
        if not allow_duplicate:
            existing = (
                db.query(MemoryRecord)
                .filter(
                    MemoryRecord.user_id == user_id,
                    MemoryRecord.content_hash == c_hash,
                    MemoryRecord.is_dismissed == False,
                )
                .order_by(MemoryRecord.created_at.desc())
                .first()
            )
            if existing is not None:
                return {
                    "id": existing.id,
                    "bank_id": existing.bank_id,
                    "memory_type": existing.memory_type,
                    "category_label": existing.category_label,
                    "content": existing.content,
                    "context": existing.context,
                    "source_experience": existing.source_experience,
                    "tags": existing.tags or [],
                    "confidence_type": existing.confidence_type,
                    "confidence_score": existing.confidence_score,
                    "source_mode": existing.source_mode,
                    "hindsight_operation_id": existing.hindsight_operation_id,
                    "hindsight_document_id": existing.hindsight_document_id,
                    "synced_to_hindsight": existing.source_mode == "live_hindsight",
                    "live_sync_error": None,
                    "deduplicated": True,
                    "created_at": existing.created_at.isoformat() if existing.created_at else None,
                }

        doc_id = f"tm_u{user_id}_{uuid.uuid4().hex[:12]}"
        source_mode = "demo_memory" if not settings.HINDSIGHT_API_KEY else "local_fallback"
        operation_id: Optional[str] = None
        synced_live = False
        live_error: Optional[str] = None

        client = self._get_live_client()
        if client is not None:
            try:
                def _do_retain():
                    self._ensure_bank(client, bank_id, user_id)
                    meta_str = {str(k): str(v) for k, v in (metadata or {}).items()}
                    return client.retain(
                        bank_id=bank_id,
                        content=clean_content,
                        context=context,
                        document_id=doc_id,
                        metadata=meta_str or None,
                        tags=norm_tags or None,
                    )

                resp = _run_safely(_do_retain)
                if not getattr(resp, "success", True):
                    raise RuntimeError("Hindsight retain reported success=False")
                operation_id = getattr(resp, "operation_id", None)
                source_mode = "live_hindsight"
                synced_live = True
                self._last_live_check_ok = True
                self._last_error = None
            except Exception as exc:
                live_error = str(exc)
                source_mode = "fallback_error"
                self._last_live_check_ok = False
                self._last_error = live_error
                logger.warning("Hindsight live retain failed for user %s, saved locally: %s", user_id, exc)
            finally:
                self._close_client(client)

        score_val = (
            float(confidence_score)
            if confidence_score is not None
            else (0.95 if confidence_type == "confirmed" else (0.85 if confidence_type == "observed" else 0.68))
        )
        cat_label = _infer_category_label(memory_type, context, norm_tags)
        src_exp = source_experience or _sanitize_text(str((metadata or {}).get("route") or context.replace("_", " ").title()))

        rec = MemoryRecord(
            user_id=user_id,
            bank_id=bank_id,
            memory_type=memory_type,
            content=clean_content,
            content_hash=c_hash,
            context=context,
            category_label=cat_label,
            source_experience=src_exp[:200],
            tags=norm_tags,
            meta=metadata or {},
            confidence_type=confidence_type,
            confidence_score=score_val,
            source_mode=source_mode,
            hindsight_operation_id=operation_id,
            hindsight_document_id=doc_id if synced_live else None,
            is_dismissed=False,
        )
        db.add(rec)

        result_msg = (
            f"Retained to Hindsight Cloud bank {bank_id}"
            if synced_live
            else (
                f"Retained locally (Hindsight Cloud error: {live_error})"
                if live_error
                else "Retained locally (Hindsight demo memory mode — API key not active)"
            )
        )
        event = LearningEvent(
            user_id=user_id,
            trip_id=trip_id,
            operation="RETAIN",
            query_or_summary=clean_content[:180],
            result_summary=result_msg[:260],
            influenced_items=norm_tags,
            source_mode=source_mode,
        )
        db.add(event)
        db.commit()
        db.refresh(rec)

        return {
            "id": rec.id,
            "bank_id": rec.bank_id,
            "memory_type": rec.memory_type,
            "category_label": rec.category_label,
            "content": rec.content,
            "context": rec.context,
            "source_experience": rec.source_experience,
            "tags": rec.tags or [],
            "confidence_type": rec.confidence_type,
            "confidence_score": rec.confidence_score,
            "source_mode": rec.source_mode,
            "hindsight_operation_id": rec.hindsight_operation_id,
            "hindsight_document_id": rec.hindsight_document_id,
            "synced_to_hindsight": synced_live,
            "live_sync_error": live_error,
            "deduplicated": False,
            "created_at": rec.created_at.isoformat() if rec.created_at else None,
        }

    def recall(
        self,
        db: Session,
        user_id: int,
        query: str,
        tags: Optional[list[str]] = None,
        limit: int = 8,
        trip_id: Optional[int] = None,
        respect_privacy: bool = True,
    ) -> dict[str, Any]:
        bank_id = self.bank_id_for_user(user_id)
        if respect_privacy and not self._user_personalization_enabled(db, user_id):
            return {
                "bank_id": bank_id,
                "query": query,
                "source_mode": "personalization_disabled",
                "live_connected": False,
                "error": None,
                "memories": [],
                "message": "Personalisation is disabled by user preference; historical memory recall skipped.",
            }

        recalled_items: list[dict[str, Any]] = []
        source_mode = "demo_memory"
        live_connected = False
        live_error: Optional[str] = None

        # Preload local records for enrichment and strict dismissal/outdated filtering
        local_records = (
            db.query(MemoryRecord)
            .filter(MemoryRecord.user_id == user_id)
            .all()
        )
        dismissed_doc_ids = {
            r.hindsight_document_id
            for r in local_records
            if (r.is_dismissed or r.confidence_type == "outdated") and r.hindsight_document_id
        }
        dismissed_hashes = {
            r.content_hash
            for r in local_records
            if (r.is_dismissed or r.confidence_type == "outdated") and r.content_hash
        }
        by_doc_id = {r.hindsight_document_id: r for r in local_records if r.hindsight_document_id}

        client = self._get_live_client()
        if client is not None:
            try:
                def _do_recall():
                    try:
                        return client.recall(
                            bank_id=bank_id,
                            query=query,
                            budget="mid",
                            tags=tags or None,
                        )
                    except Exception as exc_inner:
                        msg_in = str(exc_inner).lower()
                        if "404" in msg_in or "not found" in msg_in:
                            self._ensure_bank(client, bank_id, user_id, force=True)
                            return client.recall(
                                bank_id=bank_id,
                                query=query,
                                budget="mid",
                                tags=tags or None,
                            )
                        raise

                resp = _run_safely(_do_recall)
                raw_results = getattr(resp, "results", None)
                if raw_results is None or not isinstance(raw_results, list):
                    raise ValueError("Invalid response payload from Hindsight recall")

                seen_remote_stems: list[set[str]] = []
                remote_quota = max(2, limit - min(4, len([r for r in local_records if not r.is_dismissed and r.confidence_type != "outdated"])))
                for item in raw_results:
                    doc_id = getattr(item, "document_id", None)
                    text = getattr(item, "text", None) or str(item)
                    if doc_id and doc_id in dismissed_doc_ids:
                        continue
                    if _content_hash(user_id, text.split(" | When:")[0]) in dismissed_hashes:
                        continue
                    norm_stem = self._normalize_stem(text)
                    stem_tokens = {tok for tok in norm_stem.split() if len(tok) > 2}
                    # Deduplicate near-identical semantic chunks so one repeated fact cannot crowd out other signals
                    is_dup_remote = False
                    if stem_tokens:
                        for prev_tokens in seen_remote_stems:
                            overlap = len(stem_tokens & prev_tokens) / max(1, len(stem_tokens | prev_tokens))
                            if overlap >= 0.72:
                                is_dup_remote = True
                                break
                    if is_dup_remote:
                        continue
                    if stem_tokens:
                        seen_remote_stems.append(stem_tokens)

                    matched = by_doc_id.get(doc_id) if doc_id else None
                    item_tags = list(getattr(item, "tags", None) or (matched.tags if matched else []) or [])
                    recalled_items.append(
                        {
                            "id": matched.id if matched else getattr(item, "id", None),
                            "memory_type": getattr(item, "type", None) or (matched.memory_type if matched else "experience"),
                            "category_label": (matched.category_label if matched else _infer_category_label("experience", getattr(item, "context", "") or "", item_tags)),
                            "text": text,
                            "content": text,
                            "context": getattr(item, "context", None) or (matched.context if matched else "hindsight"),
                            "source_experience": (matched.source_experience if matched else "Hindsight Memory Bank"),
                            "tags": item_tags,
                            "confidence_type": (matched.confidence_type if matched else "observed"),
                            "confidence_score": (matched.confidence_score if matched else 0.85),
                            "source_mode": "live_hindsight",
                            "hindsight_document_id": doc_id,
                            "created_at": (
                                matched.created_at.isoformat()
                                if matched and matched.created_at
                                else getattr(item, "mentioned_at", None)
                            ),
                        }
                    )
                    if len(recalled_items) >= remote_quota:
                        break
                source_mode = "live_hindsight"
                live_connected = True
                self._last_live_check_ok = True
                self._last_error = None
            except Exception as exc:
                live_error = str(exc)
                source_mode = "fallback_error"
                self._last_live_check_ok = False
                self._last_error = live_error
                logger.warning("Hindsight live recall failed for user %s, using local fallback: %s", user_id, exc)
            finally:
                self._close_client(client)

        if not recalled_items and not live_connected:
            recalled_items = self._demo_recall(db, user_id, query, tags=tags, limit=limit)
            if live_error:
                for item in recalled_items:
                    item["fallback_reason"] = live_error

        # Merge active non-dismissed local confirmed/observed memories not already represented (prevents stale/asynchronous indexing loss)
        seen_contents = {self._normalize_stem(m.get("content") or "") for m in recalled_items}
        local_candidates = self._demo_recall(db, user_id, query, tags=tags, limit=max(limit, 12))
        for item in local_candidates:
            norm = self._normalize_stem(item.get("content") or "")
            if norm and norm not in seen_contents:
                seen_contents.add(norm)
                recalled_items.append(item)
                if len(recalled_items) >= max(limit, 12):
                    break

        db.add(
            LearningEvent(
                user_id=user_id,
                trip_id=trip_id,
                operation="RECALL",
                query_or_summary=f"Query: {query[:160]}",
                result_summary=(
                    f"Recalled {len(recalled_items)} memories from Hindsight Cloud"
                    if live_connected
                    else (
                        f"Recalled {len(recalled_items)} local memories after Hindsight error: {live_error}"
                        if live_error
                        else f"Recalled {len(recalled_items)} memories from local memory store"
                    )
                )[:260],
                influenced_items=[m["content"][:90] for m in recalled_items[:3]],
                source_mode=source_mode,
            )
        )
        db.commit()

        return {
            "bank_id": bank_id,
            "query": query,
            "source_mode": source_mode,
            "live_connected": live_connected,
            "error": live_error,
            "memories": recalled_items,
        }

    def _demo_recall(
        self,
        db: Session,
        user_id: int,
        query: str,
        tags: Optional[list[str]] = None,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        rows = (
            db.query(MemoryRecord)
            .filter(
                MemoryRecord.user_id == user_id,
                MemoryRecord.is_dismissed == False,
                MemoryRecord.confidence_type != "outdated",
            )
            .order_by(MemoryRecord.created_at.desc())
            .all()
        )
        if not rows:
            return []

        tokens = {
            w.lower()
            for w in re.findall(r"[a-zA-Z0-9]+", query)
            if len(w) > 2
        }
        tag_set = {t.lower() for t in (tags or [])}

        scored: list[tuple[float, MemoryRecord]] = []
        for idx, rec in enumerate(rows):
            text_l = rec.content.lower()
            rec_tags = {str(t).lower() for t in (rec.tags or [])}
            overlap = sum(1 for tok in tokens if tok in text_l or tok in rec_tags)
            tag_bonus = 2.0 * len(tag_set & rec_tags)
            type_bonus = (
                1.4 if rec.confidence_type == "confirmed"
                else (1.0 if rec.confidence_type == "observed" else 0.5)
            )
            recency_bonus = max(0.0, 1.0 - idx * 0.08)
            score = overlap * 1.5 + tag_bonus + type_bonus + recency_bonus
            scored.append((score, rec))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        selected = [rec for _, rec in scored[:limit]]

        return [
            {
                "id": rec.id,
                "memory_type": rec.memory_type,
                "category_label": rec.category_label or _infer_category_label(rec.memory_type, rec.context, rec.tags or []),
                "text": rec.corrected_value or rec.content,
                "content": rec.corrected_value or rec.content,
                "context": rec.context,
                "source_experience": rec.source_experience or rec.context,
                "tags": rec.tags or [],
                "confidence_type": rec.confidence_type,
                "confidence_score": rec.confidence_score or 0.85,
                "source_mode": rec.source_mode,
                "hindsight_document_id": rec.hindsight_document_id,
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
            }
            for rec in selected
        ]

    def reflect(
        self,
        db: Session,
        user_id: int,
        query: str,
        context: Optional[str] = None,
        trip_id: Optional[int] = None,
    ) -> dict[str, Any]:
        bank_id = self.bank_id_for_user(user_id)
        profile = db.query(TravelProfile).filter(TravelProfile.user_id == user_id).first()

        if profile and profile.personalization_enabled is False:
            return {
                "bank_id": bank_id,
                "query": query,
                "source_mode": "personalization_disabled",
                "live_connected": False,
                "error": None,
                "synthesis": "Personalisation is paused by your privacy control settings.",
                "patterns": [],
                "structured_patterns": {
                    "explicit_preferences": [],
                    "observed_behaviour": [],
                    "inferred_preferences": [],
                    "outdated_or_uncertain": [],
                },
                "hindsight_observations": [],
            }

        memories = (
            db.query(MemoryRecord)
            .filter(
                MemoryRecord.user_id == user_id,
                MemoryRecord.is_dismissed == False,
            )
            .order_by(MemoryRecord.created_at.desc())
            .all()
        )

        synthesis: Optional[str] = None
        hindsight_observations: list[str] = []
        source_mode = "demo_memory"
        live_connected = False
        live_error: Optional[str] = None

        client = self._get_live_client()
        if client is not None:
            try:
                def _do_reflect():
                    try:
                        return client.reflect(
                            bank_id=bank_id,
                            query=query,
                            budget="low",
                            context=context,
                            include_facts=True,
                        )
                    except Exception as exc_inner:
                        msg_in = str(exc_inner).lower()
                        if "404" in msg_in or "not found" in msg_in:
                            self._ensure_bank(client, bank_id, user_id, force=True)
                            return client.reflect(
                                bank_id=bank_id,
                                query=query,
                                budget="low",
                                context=context,
                                include_facts=True,
                            )
                        raise

                resp = _run_safely(_do_reflect)
                text_val = getattr(resp, "text", None)
                if text_val:
                    synthesis = str(text_val)
                    based_on = getattr(resp, "based_on", None)
                    for fact in (getattr(based_on, "memories", None) or []):
                        if getattr(fact, "type", None) == "observation" and getattr(fact, "text", None):
                            hindsight_observations.append(str(fact.text))
                    source_mode = "live_hindsight"
                    live_connected = True
                    self._last_live_check_ok = True
                    self._last_error = None
            except Exception as exc:
                live_error = str(exc)
                source_mode = "fallback_error"
                self._last_live_check_ok = False
                self._last_error = live_error
                logger.warning("Hindsight reflect failed for user %s: %s", user_id, exc)
            finally:
                self._close_client(client)

        structured = self._build_structured_patterns(db, user_id, memories, profile)
        flat_patterns = [
            item["label"]
            for group in (structured["observed_behaviour"], structured["inferred_preferences"])
            for item in group
        ]
        if hindsight_observations:
            for obs in hindsight_observations:
                if obs not in flat_patterns:
                    flat_patterns.insert(0, obs)

        if not synthesis:
            if flat_patterns:
                synthesis = (
                    f"Hindsight synthesis across {len(memories)} retained records: "
                    + " | ".join(flat_patterns[:4])
                )
            else:
                synthesis = (
                    "No repeated travel patterns yet. Search routes, select a journey, or record trip "
                    "feedback so Hindsight can begin reflecting on your travel habits."
                )

        db.add(
            LearningEvent(
                user_id=user_id,
                trip_id=trip_id,
                operation="REFLECT",
                query_or_summary=query[:160],
                result_summary=synthesis[:260],
                influenced_items=flat_patterns[:4],
                source_mode=source_mode,
            )
        )
        db.commit()

        return {
            "bank_id": bank_id,
            "query": query,
            "source_mode": source_mode,
            "live_connected": live_connected,
            "error": live_error,
            "synthesis": synthesis,
            "patterns": flat_patterns,
            "structured_patterns": structured,
            "hindsight_observations": hindsight_observations,
        }

    def _build_structured_patterns(
        self,
        db: Session,
        user_id: int,
        memories: list[MemoryRecord],
        profile: Optional[TravelProfile],
    ) -> dict[str, list[dict[str, Any]]]:
        dismissed = set((profile.dismissed_inferred_traits or []) if profile else [])
        corrected = dict((profile.corrected_inferred_traits or {}) if profile else {})

        explicit_preferences: list[dict[str, Any]] = []
        observed_behaviour: list[dict[str, Any]] = []
        inferred_preferences: list[dict[str, Any]] = []
        outdated_or_uncertain: list[dict[str, Any]] = []

        if profile:
            explicit_preferences.extend(
                [
                    {
                        "trait_key": "explicit_transport",
                        "label": f"Preferred transport mode: {profile.preferred_transportation.upper()}",
                        "confidence_type": "confirmed",
                        "confidence_score": 1.0,
                        "source_experience": "Personal Travel Profile",
                    },
                    {
                        "trait_key": "explicit_budget",
                        "label": f"Spending tier: {profile.budget_preference.title()} (₹{int(profile.default_budget_inr or 15000):,} per person)",
                        "confidence_type": "confirmed",
                        "confidence_score": 1.0,
                        "source_experience": "Personal Travel Profile",
                    },
                ]
            )
            if profile.interests:
                explicit_preferences.append(
                    {
                        "trait_key": "explicit_interests",
                        "label": f"Saved interests: {', '.join(profile.interests[:5])}",
                        "confidence_type": "confirmed",
                        "confidence_score": 1.0,
                        "source_experience": "Personal Travel Profile",
                    }
                )

        selections = (
            db.query(SelectedJourney)
            .filter(SelectedJourney.user_id == user_id)
            .order_by(SelectedJourney.selected_at.desc())
            .all()
        )
        feedbacks = (
            db.query(TravelFeedback)
            .filter(TravelFeedback.user_id == user_id)
            .order_by(TravelFeedback.created_at.desc())
            .all()
        )

        texts = [m.content.lower() for m in memories if m.confidence_type != "outdated"]
        all_joined = " \n ".join(texts)

        train_selections = [s for s in selections if s.mode == "train"]
        flight_selections = [s for s in selections if s.mode == "flight"]
        bus_selections = [s for s in selections if s.mode == "bus"]
        if train_selections:
            avg_tf = int(sum(float(s.selected_fare or 0) for s in train_selections) / len(train_selections))
            top_carrier = (train_selections[0].option_snapshot or {}).get("carrier_name") or "Train"
            observed_behaviour.append(
                {
                    "trait_key": "observed_train_choices",
                    "label": f"Selected {len(train_selections)} train journey(s) averaging ₹{avg_tf:,}",
                    "confidence_type": "observed",
                    "confidence_score": 0.94,
                    "source_experience": f"{top_carrier} selection history",
                }
            )
        if flight_selections:
            avg_ff = int(sum(float(s.selected_fare or 0) for s in flight_selections) / len(flight_selections))
            top_carrier = (flight_selections[0].option_snapshot or {}).get("carrier_name") or "Flight"
            observed_behaviour.append(
                {
                    "trait_key": "observed_flight_choices",
                    "label": f"Selected {len(flight_selections)} flight journey(s) averaging ₹{avg_ff:,}",
                    "confidence_type": "observed",
                    "confidence_score": 0.94,
                    "source_experience": f"{top_carrier} selection history",
                }
            )
        if bus_selections:
            avg_bf = int(sum(float(s.selected_fare or 0) for s in bus_selections) / len(bus_selections))
            top_carrier = (bus_selections[0].option_snapshot or {}).get("carrier_name") or "Bus Coach"
            observed_behaviour.append(
                {
                    "trait_key": "observed_bus_choices",
                    "label": f"Selected {len(bus_selections)} bus coach journey(s) averaging ₹{avg_bf:,}",
                    "confidence_type": "observed",
                    "confidence_score": 0.93,
                    "source_experience": f"{top_carrier} selection history",
                }
            )

        if feedbacks:
            pos = sum(1 for f in feedbacks if (f.rating or 0) >= 4 or f.transport_satisfactory is True)
            observed_behaviour.append(
                {
                    "trait_key": "observed_feedback_satisfaction",
                    "label": f"Provided {len(feedbacks)} trip feedback record(s) ({pos} positive)",
                    "confidence_type": "observed",
                    "confidence_score": 0.92,
                    "source_experience": "Post-journey feedback log",
                }
            )

        ceiling = _extract_budget_ceiling(texts)
        if ceiling or len(train_selections) >= 1 and sum(1 for t in texts if "affordable" in t or "budget" in t) >= 1:
            key = "inferred_budget_rail"
            if key not in dismissed:
                default_lbl = (
                    f"Prefers affordable trains under ₹{int(ceiling):,} when duration is reasonable"
                    if ceiling
                    else "Consistently favours cost-effective rail journeys when travel time stays practical"
                )
                inferred_preferences.append(
                    {
                        "trait_key": key,
                        "label": str(corrected.get(key) or default_lbl),
                        "confidence_type": "confirmed" if key in corrected else "inferred",
                        "confidence_score": 0.88 if len(train_selections) >= 2 else 0.72,
                        "source_experience": "Journey selections & fare comparison memories",
                        "corrected": key in corrected,
                    }
                )

        if "overnight" in all_joined or "avoid night" in all_joined or "no overnight" in all_joined:
            key = "inferred_avoid_overnight"
            if key not in dismissed:
                inferred_preferences.append(
                    {
                        "trait_key": key,
                        "label": str(corrected.get(key) or "Avoids inconvenient overnight or late-night departures"),
                        "confidence_type": "confirmed" if key in corrected else "inferred",
                        "confidence_score": 0.82,
                        "source_experience": "Departure timing feedback & memory bank",
                        "corrected": key in corrected,
                    }
                )

        if any(k in all_joined for k in ["direct flight", "direct journey", "non-stop", "convenient timing"]):
            key = "inferred_direct_comfort"
            if key not in dismissed:
                inferred_preferences.append(
                    {
                        "trait_key": key,
                        "label": str(corrected.get(key) or "Prefers direct / low-transfer journeys for comfort"),
                        "confidence_type": "confirmed" if key in corrected else "inferred",
                        "confidence_score": 0.84,
                        "source_experience": "Route comfort & transfer selections",
                        "corrected": key in corrected,
                    }
                )

        if any(k in all_joined for k in ["nature", "mountain", "hills", "ooty", "munnar", "scenic", "beach", "goa"]):
            key = "inferred_nature_destinations"
            if key not in dismissed:
                inferred_preferences.append(
                    {
                        "trait_key": key,
                        "label": str(corrected.get(key) or "Shows strong affinity for nature, hill stations, and scenic retreats"),
                        "confidence_type": "confirmed" if key in corrected else "inferred",
                        "confidence_score": 0.80,
                        "source_experience": "Retained destination & interest memories",
                        "corrected": key in corrected,
                    }
                )

        # Single weak mentions or older memories with outdated status
        for m in memories:
            if m.confidence_type == "outdated":
                outdated_or_uncertain.append(
                    {
                        "trait_key": f"memory_{m.id}",
                        "label": m.content,
                        "confidence_type": "outdated",
                        "confidence_score": m.confidence_score or 0.4,
                        "source_experience": m.source_experience or m.context,
                    }
                )
        if not inferred_preferences and len(memories) == 1:
            outdated_or_uncertain.append(
                {
                    "trait_key": "uncertain_single_observation",
                    "label": "Only 1 experience retained so far — waiting for a second choice before locking strong behavioural patterns.",
                    "confidence_type": "inferred",
                    "confidence_score": 0.45,
                    "source_experience": "Anti-overfitting safeguard (requires repeated behaviour)",
                }
            )

        return {
            "explicit_preferences": explicit_preferences,
            "observed_behaviour": observed_behaviour,
            "inferred_preferences": inferred_preferences,
            "outdated_or_uncertain": outdated_or_uncertain,
        }

    def delete_memory(self, db: Session, user_id: int, memory_id: int) -> dict[str, Any]:
        rec = (
            db.query(MemoryRecord)
            .filter(MemoryRecord.id == memory_id, MemoryRecord.user_id == user_id)
            .first()
        )
        if not rec:
            return {
                "found": False,
                "local_deleted": False,
                "hindsight_deleted": False,
                "message": "Memory record not found for this user.",
            }

        bank_id = self.bank_id_for_user(user_id)
        doc_id = rec.hindsight_document_id
        hindsight_deleted = False
        hindsight_error: Optional[str] = None

        if doc_id and settings.HINDSIGHT_API_KEY and settings.HINDSIGHT_BASE_URL:
            client = self._get_live_client()
            if client is not None:
                try:
                    def _do_del():
                        return _hs_run_async(
                            client._documents_api.delete_document(
                                bank_id=bank_id,
                                document_id=doc_id,
                                _request_timeout=client._timeout,
                            )
                        )

                    del_resp = _run_safely(_do_del)
                    hindsight_deleted = bool(getattr(del_resp, "success", True))
                except Exception as exc:
                    hindsight_error = str(exc)
                    logger.warning("Hindsight delete_document failed for %s/%s: %s", bank_id, doc_id, exc)
                finally:
                    self._close_client(client)

        db.delete(rec)
        db.add(
            LearningEvent(
                user_id=user_id,
                operation="DELETE",
                query_or_summary=f"Deleted memory #{memory_id}",
                result_summary=(
                    f"Removed locally and from Hindsight Cloud document {doc_id}"
                    if hindsight_deleted
                    else (
                        f"Removed locally; Hindsight Cloud delete failed: {hindsight_error}"
                        if hindsight_error
                        else "Removed from local memory store (no remote document ID linked)"
                    )
                )[:260],
                influenced_items=[],
                source_mode="live_hindsight" if hindsight_deleted else "demo_memory",
            )
        )
        db.commit()

        return {
            "found": True,
            "local_deleted": True,
            "hindsight_deleted": hindsight_deleted,
            "hindsight_document_id": doc_id,
            "hindsight_error": hindsight_error,
            "message": (
                "Memory deleted from both local store and Hindsight Cloud."
                if hindsight_deleted
                else (
                    f"Memory removed locally, but Hindsight Cloud deletion failed: {hindsight_error}"
                    if hindsight_error
                    else "Memory removed from local database; no live Hindsight document existed for this entry."
                )
            ),
        }

    def build_digital_twin(self, db: Session, user: User) -> dict[str, Any]:
        profile = user.profile
        trips = db.query(Trip).filter(Trip.user_id == user.id).all()
        searches = db.query(TravelSearch).filter(TravelSearch.user_id == user.id).all()
        selections = (
            db.query(SelectedJourney)
            .filter(SelectedJourney.user_id == user.id)
            .order_by(SelectedJourney.selected_at.desc())
            .all()
        )
        feedbacks = db.query(TravelFeedback).filter(TravelFeedback.user_id == user.id).all()
        expenses = (
            db.query(Expense)
            .join(Trip, Trip.id == Expense.trip_id)
            .filter(Trip.user_id == user.id)
            .all()
        )
        memories = (
            db.query(MemoryRecord)
            .filter(MemoryRecord.user_id == user.id, MemoryRecord.is_dismissed == False)
            .order_by(MemoryRecord.created_at.desc())
            .all()
        )
        events = (
            db.query(LearningEvent)
            .filter(LearningEvent.user_id == user.id)
            .order_by(LearningEvent.created_at.desc())
            .limit(12)
            .all()
        )

        structured = self._build_structured_patterns(db, user.id, memories, profile)
        patterns = [
            item["label"]
            for group in (structured["observed_behaviour"], structured["inferred_preferences"])
            for item in group
        ]

        # Real observed transport mode
        train_sel = sum(1 for s in selections if s.mode == "train")
        flight_sel = sum(1 for s in selections if s.mode == "flight")
        if train_sel or flight_sel:
            dominant_mode = "train" if train_sel >= flight_sel else "flight"
        else:
            dominant_mode = profile.preferred_transportation if profile else "either"

        # Real average travel budget
        sel_fares = [float(s.selected_fare) for s in selections if (s.selected_fare or 0) > 0]
        trip_budgets = [float(t.budget_per_person) for t in trips if (t.budget_per_person or 0) > 0]
        avg_budget_inr = (
            round(sum(sel_fares) / len(sel_fares), 2)
            if sel_fares
            else (
                round(sum(trip_budgets) / len(trip_budgets), 2)
                if trip_budgets
                else float(profile.default_budget_inr if profile and profile.default_budget_inr else 15000.0)
            )
        )

        # Typical trip duration
        trip_days = [int(t.days) for t in trips if t.days]
        typical_days = (
            round(sum(trip_days) / len(trip_days), 1)
            if trip_days
            else (profile.preferred_trip_duration_days if profile and profile.preferred_trip_duration_days else 4)
        )

        # Preferred timings from selected journeys
        dep_buckets: dict[str, int] = {}
        class_counts: dict[str, int] = {}
        direct_count = 0
        for s in selections:
            snap = s.option_snapshot or {}
            dep_str = str(snap.get("departure_time") or "")
            m_hr = re.search(r"(\d{2}):\d{2}", dep_str)
            if m_hr:
                hr = int(m_hr.group(1))
                bucket = (
                    "Morning (05:00-11:59)" if 5 <= hr < 12
                    else ("Afternoon (12:00-16:59)" if 12 <= hr < 17
                    else ("Evening (17:00-21:59)" if 17 <= hr < 22 else "Night / Late"))
                )
                dep_buckets[bucket] = dep_buckets.get(bucket, 0) + 1
            cls_val = snap.get("selected_class") or snap.get("cabin_class") or (snap.get("classes") or [None])[0]
            if cls_val:
                class_counts[str(cls_val)] = class_counts.get(str(cls_val), 0) + 1
            if int(snap.get("stops") or snap.get("transfers") or 0) == 0:
                direct_count += 1

        pref_timings = (
            max(dep_buckets.items(), key=lambda x: x[1])[0]
            if dep_buckets
            else (profile.preferred_departure_time.title() if profile and profile.preferred_departure_time else "Flexible")
        )
        freq_class = (
            max(class_counts.items(), key=lambda x: x[1])[0]
            if class_counts
            else (profile.preferred_train_class if profile else "3A / Economy")
        )
        most_selected_type = (
            f"Direct {dominant_mode.title()}"
            if selections and direct_count >= len(selections) / 2
            else (f"Connecting {dominant_mode.title()}" if selections else "Not enough selections yet")
        )

        total_estimated_spend = round(sum(float(t.total_budget or 0) for t in trips), 2)
        total_expenses = round(sum(float(e.actual_amount or 0) for e in expenses), 2)
        spending_summary = (
            f"Logged ₹{int(total_expenses):,} across {len(expenses)} expense(s)"
            if expenses
            else (
                f"Selected journeys average ₹{int(avg_budget_inr):,} per booking"
                if sel_fares
                else f"Target budget tier: {(profile.budget_preference if profile else 'balanced').title()}"
            )
        )

        # Dynamic travel personality label
        interests = list((profile.interests if profile else []) or [])
        interest_l = {i.lower() for i in interests}
        budget_tier = profile.budget_preference if profile else "balanced"
        sufficient_data = bool(len(selections) + len(trips) + len(memories) + len(feedbacks) >= 1)

        if not sufficient_data:
            personality = "New Traveller"
            personality_summary = (
                "Your Personal Travel Digital Twin is warming up. Save your travel preferences, "
                "search a route, or complete a journey selection so TripMind can learn from real behaviour."
            )
            onboarding_message = (
                "No historical journeys or memories recorded yet. Set your Travel Preferences and plan "
                "your first journey (e.g., Hyderabad to Mysore) to activate personalised Hindsight learning."
            )
        else:
            onboarding_message = None
            if budget_tier == "budget" or (train_sel > flight_sel and avg_budget_inr < 5000):
                personality = "Budget Explorer"
            elif budget_tier == "premium" or (flight_sel > train_sel and profile and profile.preferred_flight_cabin in {"business", "first"}):
                personality = "Comfort Seeker"
            elif any(k in interest_l for k in {"nature", "mountains", "nature and mountains", "wildlife", "beaches"}):
                personality = "Nature Enthusiast"
            elif any(k in interest_l for k in {"adventure", "trekking", "adventure and trekking"}):
                personality = "Adventure Traveller"
            else:
                personality = "Balanced Traveller"

            personality_summary = (
                f"{personality} • Favours {dominant_mode} travel around ₹{int(avg_budget_inr):,}, "
                f"typically {pref_timings.lower()} departures"
                + (f", drawn to {', '.join(interests[:3])}" if interests else "")
                + "."
            )

        confidence = min(
            0.96,
            round(0.28 + 0.08 * len(memories) + 0.09 * len(selections) + 0.07 * len(trips) + 0.06 * len(feedbacks), 2),
        )
        ceiling = _extract_budget_ceiling([m.content.lower() for m in memories])

        confirmed_preferences = {
            "preferred_transportation": profile.preferred_transportation if profile else "train",
            "budget_preference": budget_tier,
            "accommodation_preference": profile.accommodation_preference if profile else "boutique_hotel",
            "preferred_travel_pace": profile.preferred_travel_pace if profile else "moderate",
            "interests": interests,
            "food_preferences": list((profile.food_preferences if profile else []) or []),
            "comfort_preferences": list((profile.comfort_preferences if profile else []) or []),
            "preferred_departure_time": profile.preferred_departure_time if profile else "any",
            "preferred_train_class": profile.preferred_train_class if profile else "3A",
            "preferred_flight_cabin": profile.preferred_flight_cabin if profile else "economy",
            "preferred_airlines": list((profile.preferred_airlines if profile else []) or []),
            "default_budget_inr": float(profile.default_budget_inr if profile and profile.default_budget_inr else 15000.0),
            "max_trip_budget_inr": profile.max_trip_budget_inr if profile else None,
            "preferred_accommodation_budget_inr": profile.preferred_accommodation_budget_inr if profile else None,
            "preferred_trip_duration_days": profile.preferred_trip_duration_days if profile else 4,
            "preferred_seasons": list((profile.preferred_seasons if profile else []) or []),
            "travel_party_type": profile.travel_party_type if profile else "friends",
            "personalization_enabled": self._user_personalization_enabled(db, user.id),
        }

        inferred_cards = [
            {
                "trait": item["trait_key"].replace("inferred_", "").replace("_", " ").title(),
                "trait_key": item["trait_key"],
                "confidence": "High" if item["confidence_score"] >= 0.8 else "Moderate",
                "confidence_score": item["confidence_score"],
                "detail": item["label"],
                "source_experience": item["source_experience"],
                "corrected": bool(item.get("corrected", False)),
            }
            for item in structured["inferred_preferences"]
        ]

        return {
            "user_id": user.id,
            "user_name": user.name,
            "home_city": user.home_city or "Hyderabad",
            "bank_id": self.bank_id_for_user(user.id),
            "hindsight_mode": settings.hindsight_mode,
            "personalization_enabled": self._user_personalization_enabled(db, user.id),
            "sufficient_data": sufficient_data,
            "onboarding_message": onboarding_message,
            "travel_personality": personality,
            "personality_summary": personality_summary,
            "total_memories": len(memories),
            "trips_analyzed": len(trips),
            "searches_count": len(searches),
            "selections_count": len(selections),
            "feedback_count": len(feedbacks),
            "learning_events": len(events),
            "dominant_mode": dominant_mode,
            "preferred_budget_tier": budget_tier,
            "budget_ceiling_inr": ceiling,
            "learned_patterns": patterns,
            "confirmed_preferences": confirmed_preferences,
            "inferred_preferences": inferred_cards,
            "preference_layers": structured,
            "stats": {
                "total_memories": len(memories),
                "total_trips": len(trips),
                "total_actual_spend": total_expenses,
                "total_estimated_spend": total_estimated_spend,
                "searches_count": len(searches),
                "selections_count": len(selections),
                "feedback_count": len(feedbacks),
                "learning_events": len(events),
            },
            "confidence_score": confidence,
            "interests": interests,
            "travel_insights": {
                "most_preferred_transport_mode": dominant_mode.title(),
                "average_travel_budget_inr": avg_budget_inr,
                "budget_basis": "observed_selections" if sel_fares else ("saved_trips" if trip_budgets else "profile_default"),
                "most_selected_journey_type": most_selected_type,
                "favourite_destination_categories": interests[:5] if interests else ["Pending exploration"],
                "preferred_departure_timings": pref_timings,
                "typical_trip_duration_days": typical_days,
                "frequently_selected_travel_class": freq_class,
                "travel_spending_patterns": spending_summary,
            },
        }


hindsight_service = HindsightMemoryService()

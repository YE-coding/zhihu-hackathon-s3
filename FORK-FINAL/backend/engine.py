"""
FORK-FINAL Session State Machine & 91-Node Decision Engine
Strictly follows V4 Gates G1, G2, G3:
- Loads all 91 nodes from data/questions.json
- Whitelist-only state updates (never eval/exec)
- Guard & skip_routes / skip_next (skip never triggers NO state/signals)
- Known-fact reuse without double-counting signals
- Event-replay state reconstruction for /back and idempotency
- G1/G2 mode: conservative_skip=False (only explicit guard, known-fact, and configured branches skip)
- G3 mode: conservative_skip=True (value-of-information pruning over full market pool, never skips critical budget/model/compatibility/physical boundary or when uncertain)
"""
import copy
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from catalog import ATTR_TO_GROUP, CORE_GROUPS, CatalogStore
from zhihu import available_topics
from verification import mainland_date
from short_flow import NODES as SHORT_NODES, apply_answer as apply_short_answer
from short_result import decision_details
from decision_ops import (
    _clean_conflict,
    compute_pairwise_weights,
    detect_conflict,
    next_pairwise_comparison,
    select_pairwise_groups,
    settle_final_result,
)
from ranking import (
    CHAPTER_TO_STAGE,
    STAGE_CHAPTERS,
    compute_group_weights,
    compute_turn_ranking,
    score_products_with_weights,
    screen_all_products,
)


# Whitelisted state paths that questions.json may write
ALLOWED_PATHS = {
    "budget.max",
    "candidate.user_ids",
    "constraints.exclude_in_ear",
    "constraints.exclude_over_ear",
    "constraints.required_interface",
    "constraints.minimum_continuous_hours",
    "devices.primary",
    "entry.mode",
    "motivation.attractive_feature",
    "motivation.context",
    "motivation.primary",
    "preferences.form",
}


def _get_path(state: Dict[str, Any], path: str) -> Any:
    parts = path.split(".")
    cur: Any = state
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def _set_path(state: Dict[str, Any], path: str, value: Any) -> None:
    if not (path.startswith("facts.") or path in ALLOWED_PATHS):
        raise ValueError(f"Path not whitelisted: {path}")
    parts = path.split(".")
    cur = state
    for p in parts[:-1]:
        if p not in cur or not isinstance(cur[p], dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = value


def _check_guard(state: Dict[str, Any], guard_list: Optional[List[Dict[str, Any]]]) -> bool:
    if not guard_list:
        return True
    for cond in guard_list:
        val = _get_path(state, cond["path"])
        expected = cond.get("equals")
        if expected is None:
            if val is not None:
                return False
        else:
            if val != expected:
                return False
    return True


def _eval_skip_routes(state: Dict[str, Any], node: Dict[str, Any]) -> Optional[str]:
    for route in node.get("skip_routes", []) or []:
        if _check_guard(state, route.get("when")):
            return route.get("next")
    return node.get("skip_next")


def _new_base_state(
    session_id: str,
    catalog: CatalogStore,
    mode: str = "explore",
    user_product_ids: Optional[List[str]] = None,
    conservative_skip: bool = False,
    flow: str = "classic",
    as_of: Optional[str] = None,
) -> Dict[str, Any]:
    quick = (mode == "quick") or bool(user_product_ids)
    entry_cursor = catalog.questions_raw.get("quick_entry", "01.02") if quick else catalog.questions_raw.get("entry", "00.01")
    if quick and user_product_ids:
        entry_cursor = "01.03"

    if flow == "short-1":
        entry_cursor = "s.scene"
    state: Dict[str, Any] = {
        "flow": flow,
        "as_of": as_of or mainland_date(),
        "session_id": session_id,
        "revision": 0,
        "config_version": catalog.config_version,
        "catalog_version": catalog.catalog_version,
        "status": "active",
        "conservative_skip": conservative_skip,
        "entry": {"mode": "known_candidate" if quick else "explore", "quick": quick},
        "cursor": entry_cursor,
        "chapter": entry_cursor.split(".")[0],
        "motivation": {"primary": None, "context": None, "attractive_feature": None},
        "facts": {
            "has_candidates": True if user_product_ids else None,
        },
        "devices": {"primary": None, "secondary": []},
        "budget": {"max": None, "currency": "CNY"},
        "constraints": {
            "exclude_in_ear": None,
            "exclude_over_ear": None,
            "required_interface": None,
            "minimum_continuous_hours": None,
        },
        "preferences": {
            "form": None,
            "signals": {},
            "weights": {},
            "pairwise": [],
            "pairwise_weights": {},
        },
        "candidate": {
            "user_ids": list(user_product_ids or []),
            "initial_user_ids": list(user_product_ids or []),
            "suggested_id": None,
            "discovered_ids": [],
            "manual_excluded_ids": [],
            "states": {},
        },
        "history": [],
        "notes": [],
        "idempotency": {},
        "conflicts": {"active": None, "resolved": [], "resume_cursor": None},
        "knowledge_seen": [],
        "stage_rank": [],
        "stage_weights": {},
        "stage_summary": {},
        "current_turn_rank": [],
        "turn_rank_basis": ["baseline"],
        "final_rank": [],
        "result": None,
    }
    return state


class DecisionEngine:
    def __init__(self, catalog: CatalogStore):
        self.catalog = catalog
        self.sessions: Dict[str, Dict[str, Any]] = {}

    def _selected_ids(self, ids: List[str]) -> List[str]:
        valid = list(dict.fromkeys(pid for pid in ids if pid in self.catalog.product_map))
        if len(valid) > 3:
            raise ValueError("每次最多比较三款耳机")
        return valid

    def _screen_session(self, state: Dict[str, Any], refill: bool = False) -> Dict[str, Any]:
        selection = state["candidate"]
        selected = selection["user_ids"]
        if not selected:
            return screen_all_products(self.catalog.products, state)

        if refill and state.get("flow") != "short-1":
            suggested = None
            if len(selected) == 2 and state["budget"]["max"] is not None:
                market = screen_all_products(self.catalog.products, state)
                eligible = [row for row in market["eligible"] if row["product"]["id"] not in selected]
                previous = selection["suggested_id"]
                if any(row["product"]["id"] == previous for row in eligible):
                    suggested = previous
                else:
                    ranked = score_products_with_weights(eligible, compute_group_weights(state), state)
                    suggested = ranked[0]["product_id"] if ranked else None
            selection["suggested_id"] = suggested

        scoped_ids = selected + ([selection["suggested_id"]] if selection["suggested_id"] else [])
        return screen_all_products([self.catalog.product_map[pid] for pid in scoped_ids], state)

    def start_session(
        self,
        mode: str = "explore",
        user_product_ids: Optional[List[str]] = None,
        conservative_skip: bool = False,
        flow: str = "classic",
    ) -> Dict[str, Any]:
        if flow not in ("classic", "short-1"):
            raise ValueError("不支持的决策流程")
        sid = f"s_{uuid.uuid4().hex}"
        valid_ids = self._selected_ids(user_product_ids or [])
        state = _new_base_state(sid, self.catalog, mode, valid_ids, conservative_skip, flow)
        screened = self._screen_session(state)

        # Initial turn rank
        weights = compute_group_weights(state)
        init_rank = score_products_with_weights(screened["eligible"] + screened["pending"], weights, state)
        state["current_turn_rank"] = init_rank
        state["stage_rank"] = init_rank
        state["stage_weights"] = weights

        # Advance cursor through any initial guards
        skipped_log: List[Dict[str, Any]] = []
        if flow == "classic":
            self._advance_to_interactive(state, screened, skipped_log)

        self.sessions[sid] = state
        return self._build_response(state, screened, skipped_log=skipped_log)

    def get_session(self, session_id: str) -> Dict[str, Any]:
        state = self.sessions.get(session_id)
        if not state:
            raise KeyError(f"Session not found: {session_id}")
        screened = self._screen_session(state)
        return self._build_response(state, screened)

    def record_note(self, session_id: str, text: str, request_id: Optional[str] = None) -> Dict[str, Any]:
        state = self.sessions[session_id]
        if not request_id or not any(note.get("request_id") == request_id for note in state["notes"]):
            state["notes"].append({"type": "note", "text": text[:200], "ts": time.time(), "request_id": request_id})
        return self.get_session(session_id)

    def submit_answer(
        self,
        session_id: str,
        node_id: str,
        answer: Any,
        revision: Optional[int] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        state = self.sessions.get(session_id)
        if not state:
            raise KeyError(f"Session not found: {session_id}")

        if idempotency_key and idempotency_key in state["idempotency"]:
            return state["idempotency"][idempotency_key]

        if revision is not None and revision != state["revision"]:
            raise ValueError(f"REVISION_CONFLICT: expected {state['revision']}, got {revision}")

        if state["status"] != "active":
            raise ValueError(f"SESSION_NOT_ACTIVE: status={state['status']}")

        if state["cursor"] != node_id:
            raise ValueError(f"NODE_MISMATCH: expected {state['cursor']}, got {node_id}")

        if state.get("flow") == "short-1":
            return self._submit_short(state, node_id, answer, idempotency_key)

        node = self.catalog.nodes.get(node_id)
        if not node:
            raise KeyError(f"Node not found: {node_id}")

        prev_chapter = node["chapter"]
        prev_turn_rank = copy.deepcopy(state["current_turn_rank"])
        prev_turn_basis = list(state["turn_rank_basis"])
        prev_ids = {r["product_id"] for r in prev_turn_rank}

        # Apply answer to state
        next_target, parsed_val = self._apply_node_answer(state, node, answer)

        # Record event in history
        state["history"].append({
            "type": "answer",
            "node_id": node_id,
            "chapter": prev_chapter,
            "answer": parsed_val,
            "revision": state["revision"],
            "ts": time.time(),
        })
        state["revision"] += 1

        screened = self._screen_session(state, refill=True)

        # Compute turn-level local ranking
        turn_rank, turn_basis, turn_reason = compute_turn_ranking(
            screened, node, parsed_val, state, prev_turn_rank, prev_turn_basis
        )
        state["current_turn_rank"] = turn_rank
        state["turn_rank_basis"] = turn_basis

        # Candidate discovery / exclusion events
        curr_ids = {r["product_id"] for r in turn_rank}
        cand_events = []
        newly_discovered = sorted(curr_ids - prev_ids)
        newly_excluded = sorted(prev_ids - curr_ids)
        if newly_discovered:
            cand_events.append({"type": "discovered", "product_ids": newly_discovered[:10], "count": len(newly_discovered)})
        if newly_excluded:
            cand_events.append({"type": "excluded", "product_ids": newly_excluded[:10], "count": len(newly_excluded)})

        # Knowledge & highlight feedback for answered node
        answered_hl = [node["highlight_module"]] if node.get("highlight_module") else []
        knowledge_events = self._trigger_knowledge(state, node)

        # Check conflict before advancing
        conflict = _clean_conflict(detect_conflict(screened, state))
        skipped_log: List[Dict[str, Any]] = []
        if conflict:
            state["conflicts"]["active"] = conflict
            state["conflicts"]["resume_cursor"] = next_target
            state["cursor"] = "08.01"
            state["chapter"] = "08"
        else:
            state["cursor"] = next_target
            self._advance_to_interactive(state, screened, skipped_log)

        # Stage-level cumulative ranking ONLY on actual chapter completion (02-07) or 08/09
        new_chapter = state["chapter"]
        stage_updated = False
        if new_chapter != prev_chapter and prev_chapter in STAGE_CHAPTERS:
            stage_w = compute_group_weights(state, use_pairwise=False)
            prev_stage_map = {r["product_id"]: r["rank"] for r in state["stage_rank"]}
            stage_r = score_products_with_weights(
                screened["eligible"] + screened["pending"],
                stage_w,
                state,
                prev_rank_map=prev_stage_map,
                comparable_basis=True,
            )
            state["stage_rank"] = stage_r
            state["stage_weights"] = stage_w
            state["stage_summary"] = {
                "completed_chapter": prev_chapter,
                "stage_name": CHAPTER_TO_STAGE.get(prev_chapter, prev_chapter),
                "eligible_count": screened["counts"]["eligible"],
                "pending_count": screened["counts"]["pending"],
            }
            stage_updated = True

        resp = self._build_response(
            state,
            screened,
            turn_reason=turn_reason,
            cand_events=cand_events,
            knowledge_events=knowledge_events,
            answered_hl=answered_hl,
            stage_updated=stage_updated,
            skipped_log=skipped_log,
        )
        if idempotency_key:
            state["idempotency"][idempotency_key] = resp
        return resp

    def _submit_short(self, state, node_id, answer, idempotency_key):
        node = SHORT_NODES[node_id]
        state["cursor"], parsed = apply_short_answer(state, node, answer)
        state["history"].append({
            "type": "answer", "node_id": node_id, "chapter": "s", "answer": parsed,
            "revision": state["revision"], "ts": time.time(),
        })
        state["revision"] += 1
        screened = self._screen_session(state)
        weights = compute_group_weights(state)
        state["current_turn_rank"] = score_products_with_weights(screened["eligible"] + screened["pending"], weights, state)
        state["stage_weights"] = weights
        if state["cursor"] == "s.done":
            self._settle(state, screened)
            state["result"]["decision_details"] = decision_details(self.catalog, state, screened)
        highlighted = [node["highlight_module"]] if node["highlight_module"] else []
        response = self._build_response(state, screened, answered_hl=highlighted)
        if idempotency_key:
            state["idempotency"][idempotency_key] = response
        return response

    def submit_compare(
        self,
        session_id: str,
        comparison_id: str,
        chosen: str,
        revision: Optional[int] = None,
    ) -> Dict[str, Any]:
        state = self.sessions.get(session_id)
        if not state:
            raise KeyError(f"Session not found: {session_id}")
        if revision is not None and revision != state["revision"]:
            raise ValueError(f"REVISION_CONFLICT: expected {state['revision']}, got {revision}")

        screened = self._screen_session(state)
        pw_prompt = next_pairwise_comparison(state, screened)
        if not pw_prompt or pw_prompt["comparison_id"] != comparison_id:
            raise ValueError("INVALID_COMPARISON_ID")

        a = pw_prompt["left"]["attribute_id"]
        b = pw_prompt["right"]["attribute_id"]
        if chosen not in (a, b, "tie", "skip"):
            raise ValueError(f"Invalid pairwise choice: {chosen}")

        state["preferences"]["pairwise"].append({"a": a, "b": b, "choice": chosen})
        groups = select_pairwise_groups(state, screened)
        state["preferences"]["pairwise_weights"] = compute_pairwise_weights(groups, state["preferences"]["pairwise"])
        state["history"].append({
            "type": "compare",
            "comparison_id": comparison_id,
            "a": a,
            "b": b,
            "choice": chosen,
            "revision": state["revision"],
            "ts": time.time(),
        })
        state["revision"] += 1

        # Check if more pairwise comparisons remain
        next_pw = next_pairwise_comparison(state, screened)
        if not next_pw:
            # Proceed to 10.01 settlement
            state["cursor"] = "10.01"
            state["chapter"] = "10"
            self._settle(state, screened)

        return self._build_response(state, screened, stage_updated=True)

    def submit_conflict(
        self,
        session_id: str,
        conflict_id: str,
        action: str,
        new_value: Any = None,
        revision: Optional[int] = None,
    ) -> Dict[str, Any]:
        state = self.sessions.get(session_id)
        if not state:
            raise KeyError(f"Session not found: {session_id}")
        if revision is not None and revision != state["revision"]:
            raise ValueError(f"REVISION_CONFLICT: expected {state['revision']}, got {revision}")

        active_cfl = state["conflicts"].get("active")
        if not active_cfl or active_cfl["conflict_id"] != conflict_id:
            raise ValueError("NO_MATCHING_ACTIVE_CONFLICT")

        if action == "relax_budget" and new_value is not None:
            val = float(new_value)
            if val <= 0:
                raise ValueError("Budget must be positive")
            state["budget"]["max"] = val
        elif action == "relax_in_ear":
            state["constraints"]["exclude_in_ear"] = False
            state["facts"]["reject_in_ear"] = False
        elif action == "relax_interface":
            state["constraints"]["required_interface"] = None
            state["facts"]["wired_required"] = False
        elif action == "keep_constraints":
            pass
        else:
            raise ValueError(f"Unsupported conflict action: {action}")

        state["conflicts"]["resolved"].append({
            "conflict_id": conflict_id,
            "dedup_key": active_cfl["dedup_key"],
            "action": action,
            "new_value": new_value,
        })
        state["conflicts"]["active"] = None
        state["history"].append({
            "type": "conflict",
            "conflict_id": conflict_id,
            "action": action,
            "new_value": new_value,
            "revision": state["revision"],
            "ts": time.time(),
        })
        state["revision"] += 1

        screened = self._screen_session(state, refill=True)
        ranked = score_products_with_weights(screened["eligible"] + screened["pending"], compute_group_weights(state), state)
        state["current_turn_rank"] = ranked
        state["turn_rank_basis"] = ["baseline"]
        state["stage_rank"] = ranked
        state["stage_summary"] = {}
        if action == "keep_constraints" and active_cfl["type"] == "hard_constraint_empty":
            # Go directly to settlement (10.01) as no_match
            state["cursor"] = "10.01"
            state["chapter"] = "10"
            self._settle(state, screened)
        else:
            resume = state["conflicts"].get("resume_cursor") or "09.01"
            state["conflicts"]["resume_cursor"] = None
            state["cursor"] = resume
            self._advance_to_interactive(state, screened, [])

        return self._build_response(state, screened)

    def step_back(self, session_id: str, revision: Optional[int] = None) -> Dict[str, Any]:
        """Undo last answer/compare/conflict by replaying history[: -1] from clean initial state."""
        state = self.sessions.get(session_id)
        if not state:
            raise KeyError(f"Session not found: {session_id}")
        if revision is not None and revision != state["revision"]:
            raise ValueError(f"REVISION_CONFLICT: expected {state['revision']}, got {revision}")
        if not state["history"]:
            return self.get_session(session_id)

        old_history = state["history"][:-1]
        mode = "quick" if state["entry"]["quick"] else "explore"
        user_ids = state["candidate"]["initial_user_ids"]
        conservative_skip = state.get("conservative_skip", False)

        new_state = _new_base_state(
            session_id, self.catalog, mode, user_ids, conservative_skip,
            state.get("flow", "classic"), state.get("as_of"),
        )
        self.sessions[session_id] = new_state
        screened = self._screen_session(new_state)
        init_w = compute_group_weights(new_state)
        new_state["current_turn_rank"] = score_products_with_weights(screened["eligible"] + screened["pending"], init_w, new_state)
        new_state["stage_rank"] = list(new_state["current_turn_rank"])
        new_state["stage_weights"] = init_w
        if new_state["flow"] == "classic":
            self._advance_to_interactive(new_state, screened, [])

        for ev in old_history:
            if ev["type"] == "answer":
                self.submit_answer(session_id, ev["node_id"], ev["answer"])
            elif ev["type"] == "compare":
                self.submit_compare(session_id, ev["comparison_id"], ev["choice"])
            elif ev["type"] == "conflict":
                self.submit_conflict(session_id, ev["conflict_id"], ev["action"], ev.get("new_value"))

        new_state["notes"] = state["notes"]
        for restored, original in zip(new_state["history"], old_history):
            restored["ts"] = original["ts"]
        new_state["revision"] = state["revision"] + 1
        return self.get_session(session_id)

    def _apply_node_answer(self, state: Dict[str, Any], node: Dict[str, Any], answer: Any) -> Tuple[str, Any]:
        kind = node["kind"]
        if kind == "boolean":
            if isinstance(answer, str):
                ans_bool = answer.strip().lower() in ("yes", "true", "1", "y", "是")
            else:
                ans_bool = bool(answer)
            branch = node["on"]["yes"] if ans_bool else node["on"]["no"]
            for s in branch.get("set", []):
                _set_path(state, s["path"], s["value"])
            # Merge signals: max within same core group per turn, accumulate across turns up to 8
            turn_group_max: Dict[str, float] = {}
            for sig_k, sig_v in (branch.get("signals") or {}).items():
                grp = ATTR_TO_GROUP.get(sig_k, sig_k)
                if grp in CORE_GROUPS:
                    turn_group_max[grp] = max(turn_group_max.get(grp, 0.0), float(sig_v))
            for grp, delta in turn_group_max.items():
                cur = float(state["preferences"]["signals"].get(grp, 0.0))
                state["preferences"]["signals"][grp] = min(8.0, cur + delta)
            return branch["next"], ans_bool

        elif kind == "money":
            val = float(answer)
            if val <= 0:
                raise ValueError("Budget must be a positive number")
            _set_path(state, node["field"], val)
            return node["next"], val

        elif kind == "product_input":
            if isinstance(answer, list):
                pids = self._selected_ids([str(x) for x in answer])
            elif isinstance(answer, str) and answer.strip():
                pids = self._selected_ids([x.strip() for x in answer.split(",")])
            else:
                pids = []
            _set_path(state, node["field"], pids)
            return node["next"], pids

        elif kind in ("choice", "text"):
            val = str(answer).strip() if answer is not None else "unknown"
            _set_path(state, node["field"], val if val else "unknown")
            return node["next"], val

        raise ValueError(f"Unsupported node kind: {kind}")

    def _advance_to_interactive(
        self,
        state: Dict[str, Any],
        screened: Dict[str, Any],
        skipped_log: List[Dict[str, Any]],
    ) -> None:
        max_steps = len(self.catalog.nodes) + 10
        steps = 0
        while steps < max_steps:
            steps += 1
            cur_id = state["cursor"]
            node = self.catalog.nodes.get(cur_id)
            if not node:
                raise KeyError(f"Unknown cursor node: {cur_id}")

            state["chapter"] = node["chapter"]

            if node["kind"] == "event":
                if cur_id == "08.01":
                    cfl = _clean_conflict(detect_conflict(screened, state))
                    if cfl:
                        state["conflicts"]["active"] = cfl
                        state["conflicts"]["resume_cursor"] = "09.01"
                        return
                    state["cursor"] = node.get("next", "09.01")
                    continue
                elif cur_id == "09.01":
                    pw = next_pairwise_comparison(state, screened)
                    if pw:
                        return
                    state["cursor"] = node.get("next", "10.01")
                    continue
                elif cur_id == "10.01":
                    self._settle(state, screened)
                    return

            # 1. Guard check
            if not _check_guard(state, node.get("guard")):
                nxt = _eval_skip_routes(state, node)
                skipped_log.append({"node_id": cur_id, "reason": "guard_not_met", "next": nxt})
                state["cursor"] = nxt
                continue

            # 2. Known fact reuse (without double-counting signals)
            reused_next = self._try_reuse_known_fact(state, node)
            if reused_next is not None:
                skipped_log.append({"node_id": cur_id, "reason": "known_fact_reused", "next": reused_next})
                state["cursor"] = reused_next
                continue

            # 3. G3 Conservative value-of-information skip (only when enabled)
            if state.get("conservative_skip") and not node.get("critical", False):
                if self._can_conservatively_skip(state, node, screened):
                    nxt = _eval_skip_routes(state, node)
                    skipped_log.append({"node_id": cur_id, "reason": "voi_no_decision_impact", "next": nxt})
                    state["cursor"] = nxt
                    continue

            return

        raise RuntimeError("LOOP_PROTECTION_TRIGGERED: exceeded max advance steps")

    def _try_reuse_known_fact(self, state: Dict[str, Any], node: Dict[str, Any]) -> Optional[str]:
        nid = node["id"]
        # 01.01/01.02: if user already entered via quick mode with candidates, skip asking again
        if nid == "01.01" and state["facts"].get("has_candidates") is True:
            return "01.03"
        if nid == "01.02" and state["candidate"]["user_ids"]:
            return "01.03"
        # 01.03: if budget already known
        if nid == "01.03" and state["budget"]["max"] is not None:
            return "02.01"
        # 03.03: if user already expressed explicit form preference in 03.02
        if nid == "03.03" and state["preferences"].get("form") == "in_ear":
            return node["on"]["yes"]["next"]
        return None

    def _can_conservatively_skip(
        self,
        state: Dict[str, Any],
        node: Dict[str, Any],
        screened: Dict[str, Any],
    ) -> bool:
        """
        G3 conservative pruning:
        Never skip critical nodes, budget, device compatibility, physical acceptance boundaries (03.03-03.07),
        or nodes whose attributes have differentiation among active candidates.
        Only skip if:
        - Budget is confirmed AND >= 1 eligible product exists
        - Node is NOT in chapters 00/01/02/03 physical boundaries
        - Node has no attributes, OR all active eligible+pending products have identical or unknown utility on its attributes
          AND skipping does not bypass an unexplored critical subtree.
        """
        if node["chapter"] in ("00", "01", "02"):
            return False
        if node["id"] in ("03.01", "03.02", "03.03", "03.04", "03.05", "03.06", "03.07"):
            return False
        if state["budget"]["max"] is None:
            return False

        active_pool = screened["eligible"] + screened["pending"]
        if len(active_pool) <= 1:
            return False

        # Only skip leaf-like follow-up nodes where skip_next == yes.next == no.next (no subtree bypass)
        if node["kind"] != "boolean":
            return False
        yes_next = node.get("on", {}).get("yes", {}).get("next")
        no_next = node.get("on", {}).get("no", {}).get("next")
        skip_next = node.get("skip_next")
        if not (yes_next == no_next == skip_next):
            return False

        # Check if any active product differs on this node's attribute groups
        groups = [ATTR_TO_GROUP[a] for a in (node.get("attributes") or []) if a in ATTR_TO_GROUP]
        if not groups:
            return True

        for g in groups:
            vals = set()
            for item in active_pool:
                u = item["product"].get("assessments", {}).get(g, {}).get("utility")
                if u is None:
                    # Unknown data: cannot prove no impact -> do NOT skip
                    return False
                vals.add(round(u, 2))
            if len(vals) >= 2:
                return False

        return True

    def _trigger_knowledge(self, state: Dict[str, Any], node: Dict[str, Any]) -> List[Dict[str, Any]]:
        attrs = set(node.get("attributes") or [])
        groups = {ATTR_TO_GROUP[a] for a in attrs if a in ATTR_TO_GROUP}
        seen = set(state["knowledge_seen"])
        triggered = []
        for item in self.catalog.knowledge_items:
            kid = item.get("knowledge_id")
            k_attr = item.get("attribute")
            if kid and kid not in seen and (k_attr in attrs or k_attr in groups):
                seen.add(kid)
                state["knowledge_seen"].append(kid)
                triggered.append(item)
                if len(triggered) >= 1:
                    break
        return triggered

    def _settle(self, state: Dict[str, Any], screened: Dict[str, Any]) -> None:
        result, final_rank, final_weights = settle_final_result(state, screened, self.catalog.products)
        state["result"] = result
        state["final_rank"] = final_rank
        state["stage_weights"] = final_weights
        state["status"] = "completed"

    def _workbench_products(self, state: Dict[str, Any], screened: Dict[str, Any]) -> List[Dict[str, Any]]:
        selected = state["candidate"]["user_ids"]
        if state.get("flow") == "short-1":
            before_budget = state["cursor"] in ("s.scene", "s.budget")
        else:
            before_budget = state["budget"]["max"] is None
        if before_budget and not selected:
            return []
        ranks = state["final_rank"] if state["status"] == "completed" else state["current_turn_rank"]
        rank_by_id = {row["product_id"]: row for row in ranks}
        screened_by_id = {row["product"]["id"]: row for kind in ("eligible", "pending", "excluded") for row in screened[kind]}
        ids = selected if before_budget else list(rank_by_id) + [pid for pid in selected if pid not in rank_by_id]
        products = []
        for pid in ids:
            row = screened_by_id[pid]
            product = row["product"]
            details = self.catalog.summarize_product(product, state.get("as_of")) if selected or len(ids) == 1 else {}
            item = {**details, **rank_by_id.get(pid, {})}
            item.update(product_id=pid, state=row["state"], reason_codes=row["reasons"],
                        is_user_candidate=pid in selected, is_suggested=pid == state["candidate"]["suggested_id"])
            if before_budget or item["state"] != "eligible":
                item.update(rank=None, rank_change=None)
            products.append(item)
        return products

    def _history_entries(self, state: Dict[str, Any]) -> List[Dict[str, Any]]:
        events = []
        for event in state["history"] + state["notes"]:
            entry = {key: value for key, value in event.items() if key not in ("request_id", "revision")}
            if event["type"] == "answer":
                node = SHORT_NODES.get(event["node_id"]) or self.catalog.nodes[event["node_id"]]
                entry["question"] = node["question"]
                if node["kind"] == "product_input":
                    entry["answer"] = [self.catalog.product_map[pid]["name"] for pid in event["answer"]]
            events.append(entry)
        return sorted(events, key=lambda event: event["ts"])

    def _build_response(
        self,
        state: Dict[str, Any],
        screened: Dict[str, Any],
        turn_reason: str = "",
        cand_events: Optional[List[Dict[str, Any]]] = None,
        knowledge_events: Optional[List[Dict[str, Any]]] = None,
        answered_hl: Optional[List[str]] = None,
        stage_updated: bool = False,
        skipped_log: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        cur_node = SHORT_NODES.get(state["cursor"]) or self.catalog.nodes.get(state["cursor"])
        next_q = None
        next_hl: List[str] = []
        comparison = None
        conflict = state["conflicts"].get("active")

        if state["status"] == "active":
            if conflict:
                pass
            elif state["cursor"] == "09.01":
                comparison = next_pairwise_comparison(state, screened)
            elif cur_node and cur_node["kind"] != "event":
                next_q = {
                    "id": cur_node["id"],
                    "chapter": cur_node["chapter"],
                    "kind": cur_node["kind"],
                    "question": cur_node["question"],
                    "options": cur_node.get("options"),
                    "attributes": cur_node.get("attributes", []),
                    "highlight_module": cur_node.get("highlight_module"),
                    "notes": cur_node.get("notes", ""),
                }
                if cur_node.get("highlight_module"):
                    next_hl = [cur_node["highlight_module"]]

        # Presentation mode
        if state["status"] == "completed":
            pres_mode = "result"
        elif len(state["candidate"]["user_ids"]) == 1:
            pres_mode = "single"
        elif state["candidate"]["user_ids"]:
            pres_mode = "multi"
        elif ((state.get("flow") == "short-1" and state["cursor"] in ("s.scene", "s.budget")) or
              (state.get("flow") != "short-1" and state["budget"]["max"] is None)):
            pres_mode = "exploded"
        elif len(screened["eligible"]) + len(screened["pending"]) == 1:
            pres_mode = "single"
        else:
            pres_mode = "multi"

        answered_cnt = sum(1 for h in state["history"] if h["type"] == "answer")
        return {
            "flow": state.get("flow", "classic"),
            "session_id": state["session_id"],
            "revision": state["revision"],
            "config_version": state["config_version"],
            "catalog_version": state["catalog_version"],
            "status": state["status"],
            "chapter": state["chapter"],
            "stage": CHAPTER_TO_STAGE.get(state["chapter"], "现状"),
            "presentation_mode": pres_mode,
            "workbench_products": self._workbench_products(state, screened),
            "selected_product_ids": list(state["candidate"]["user_ids"]),
            "form_preference": state["preferences"]["form"],
            "history": self._history_entries(state),
            "next_question": next_q,
            "progress": {
                "chapter": state["chapter"],
                "stage": CHAPTER_TO_STAGE.get(state["chapter"], "现状"),
                "answered": answered_cnt,
                "skipped_last_turn": len(skipped_log or []),
                "skipped_details": skipped_log or [],
                "stage_finished": stage_updated,
            },
            "facts": state["facts"],
            "budget": state["budget"],
            "constraints": state["constraints"],
            "devices": state["devices"],
            "motivation": state["motivation"],
            "current_turn_rank": state["current_turn_rank"],
            "turn_rank_basis": state["turn_rank_basis"],
            "turn_rank_reason": turn_reason,
            "stage_rank": state["stage_rank"],
            "stage_weights": state["stage_weights"],
            "stage_rank_updated": stage_updated,
            "final_rank": state["final_rank"],
            "candidate_events": cand_events or [],
            "candidate_counts": screened["counts"],
            "user_candidate_states": (state["result"] or {}).get("user_candidate_states", []),
            "stage_summary": state["stage_summary"],
            "knowledge_events": knowledge_events or [],
            "zhihu_topics": available_topics(state["facts"]) if state["status"] == "active" else [],
            "answered_highlight": answered_hl or [],
            "next_highlight": next_hl,
            "conflict": conflict,
            "comparison": comparison,
            "result": state["result"],
        }

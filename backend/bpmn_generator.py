"""
BPMN 2.0 XML Generator and Automatic BPMNDI Layout Engine.

Converts structured BPMN model JSON (tasks, events, gateways, sequence_flows)
into valid, standard-compliant BPMN 2.0 XML with full diagram interchange (BPMNDI)
layout coordinates rendered Left-to-Right.

Universally supports swimlanes (BPMN Collaboration, Participant pool, and LaneSet)
whenever a process has more than one distinct actor.
"""

from typing import Dict, Any, List, Tuple, Set, Union, Optional
from collections import defaultdict, deque
import re
import xml.sax.saxutils as saxutils
from models import BPMNModelResponse


# Standard BPMN element dimensions (width, height in pixels)
ELEMENT_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "startEvent": (36, 36),
    "endEvent": (36, 36),
    "task": (100, 80),
    "exclusiveGateway": (50, 50),
    "parallelGateway": (50, 50),
}

# Layout spacing constants
START_X_DEFAULT = 160
START_X_SWIMLANE = 220
BASE_Y = 220
LAYER_X_SPACING = 190
BRANCH_Y_SPACING = 130
BASE_LANE_HEIGHT = 160
POOL_START_X = 100
POOL_START_Y = 60
POOL_HEADER_WIDTH = 30


def escape_xml(text: str) -> str:
    """Escapes XML special characters for safe inclusion in attributes and text."""
    if not text:
        return ""
    return saxutils.escape(str(text), {'"': "&quot;", "'": "&apos;"})


def make_safe_id(text: str) -> str:
    """Generates an XML ID-safe alphanumeric token from arbitrary text."""
    cleaned = re.sub(r'[^a-zA-Z0-9_]', '_', str(text)).strip('_')
    return cleaned or "item"


def assign_actors_to_flow_nodes(
    all_nodes: Dict[str, Dict[str, Any]],
    normalized_flows: List[Dict[str, Any]],
    unique_actors: List[str],
) -> Dict[str, str]:
    """
    Universally assigns an actor to EVERY node in the process model:
    1. Tasks with defined 'actor' matching unique_actors keep their actor.
    2. Gateways, events, and tasks without actors are assigned to the lane
       of the nearest task in the flow (before or after it) using bidirectional
       BFS graph traversal.
    """
    if not unique_actors:
        return {n_id: "" for n_id in all_nodes}

    # Canonical actor lookup (case-insensitive)
    actor_lookup = {act.lower(): act for act in unique_actors}
    node_actor: Dict[str, str] = {}

    # Step 1: Assign directly specified task actors
    for n_id, n_data in all_nodes.items():
        if n_data["category"] == "task":
            raw_actor = (n_data.get("actor") or "").strip()
            if raw_actor.lower() in actor_lookup:
                node_actor[n_id] = actor_lookup[raw_actor.lower()]

    # Step 2: Build bidirectional adjacency graph
    # For each node, store list of (neighbor_id, direction) where direction is 'incoming' or 'outgoing'
    neighbors: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    for flow in normalized_flows:
        src = flow["from"]
        tgt = flow["to"]
        if src in all_nodes and tgt in all_nodes:
            neighbors[src].append((tgt, "outgoing"))
            neighbors[tgt].append((src, "incoming"))

    # Step 3: Run bidirectional BFS for any unassigned node
    for n_id in all_nodes:
        if n_id in node_actor:
            continue

        visited: Set[str] = {n_id}
        # queue element: (current_node_id, distance, first_direction)
        queue: deque = deque([(n_id, 0, None)])
        candidates_by_dist: Dict[int, List[Tuple[str, Optional[str]]]] = defaultdict(list)

        while queue:
            curr, dist, first_dir = queue.popleft()

            # If this neighbor has an assigned actor and is not the origin node
            if curr != n_id and curr in node_actor:
                candidates_by_dist[dist].append((curr, first_dir))
                continue

            # Don't explore deeper if we already discovered candidates at a closer distance
            if candidates_by_dist and dist >= min(candidates_by_dist.keys()):
                continue

            for nbr, direction in neighbors.get(curr, []):
                if nbr not in visited and nbr in all_nodes:
                    visited.add(nbr)
                    dir_to_pass = first_dir if first_dir is not None else direction
                    queue.append((nbr, dist + 1, dir_to_pass))

        if candidates_by_dist:
            min_dist = min(candidates_by_dist.keys())
            cands = candidates_by_dist[min_dist]
            # Tie-breaker: prefer incoming predecessor (the flow that led into this event/gateway)
            incoming_cands = [c for c in cands if c[1] == "incoming"]
            if incoming_cands:
                chosen_cand = incoming_cands[0][0]
            else:
                chosen_cand = cands[0][0]
            node_actor[n_id] = node_actor[chosen_cand]
        else:
            # Fallback for completely disconnected nodes
            node_actor[n_id] = unique_actors[0]

    return node_actor


class OccupancyTracker:
    """
    Maintains 2D bounding boxes and line segments for all placed visual elements
    (nodes, lane boundaries, sequence-flow lines, and already-placed labels).
    Evaluates candidate bounding boxes to guarantee human-readable, collision-free layout.
    """
    def __init__(self):
        self.boxes: List[Dict[str, Any]] = []
        self.segments: List[Dict[str, Any]] = []

    def add_box(self, elem_id: str, category: str, x: float, y: float, width: float, height: float):
        self.boxes.append({
            "id": elem_id,
            "category": category,
            "x": float(x),
            "y": float(y),
            "width": float(width),
            "height": float(height),
        })

    def add_segment(self, elem_id: str, p1: Tuple[float, float], p2: Tuple[float, float]):
        self.segments.append({
            "id": elem_id,
            "p1": (float(p1[0]), float(p1[1])),
            "p2": (float(p2[0]), float(p2[1])),
        })

    def is_box_colliding(
        self,
        candidate_x: float,
        candidate_y: float,
        width: float,
        height: float,
        ignore_ids: Optional[Set[str]] = None,
        padding: float = 4.0,
    ) -> bool:
        """Checks if a candidate bounding box collides with any registered box or line segment."""
        ignore = ignore_ids or set()
        c_min_x = candidate_x - padding
        c_max_x = candidate_x + width + padding
        c_min_y = candidate_y - padding
        c_max_y = candidate_y + height + padding

        # 1. Check collision with existing boxes (nodes, other labels)
        for b in self.boxes:
            if b["id"] in ignore:
                continue
            b_min_x = b["x"]
            b_max_x = b["x"] + b["width"]
            b_min_y = b["y"]
            b_max_y = b["y"] + b["height"]

            if not (c_max_x <= b_min_x or c_min_x >= b_max_x or c_max_y <= b_min_y or c_min_y >= b_max_y):
                return True

        # 2. Check intersection with line segments
        for seg in self.segments:
            if seg["id"] in ignore:
                continue
            p1, p2 = seg["p1"], seg["p2"]
            s_min_x, s_max_x = min(p1[0], p2[0]), max(p1[0], p2[0])
            s_min_y, s_max_y = min(p1[1], p2[1]), max(p1[1], p2[1])

            if s_max_x < c_min_x or s_min_x > c_max_x or s_max_y < c_min_y or s_min_y > c_max_y:
                continue

            # Check horizontal segment crossing
            if abs(p1[1] - p2[1]) < 1e-3:
                seg_y = p1[1]
                if c_min_y <= seg_y <= c_max_y and not (s_max_x < candidate_x or s_min_x > candidate_x + width):
                    return True
            # Check vertical segment crossing
            elif abs(p1[0] - p2[0]) < 1e-3:
                seg_x = p1[0]
                if c_min_x <= seg_x <= c_max_x and not (s_max_y < candidate_y or s_min_y > candidate_y + height):
                    return True

        return False

    @staticmethod
    def is_crossing_lane_boundary(candidate_y: float, height: float, lane_splits: List[float], padding: float = 4.0) -> bool:
        """Returns True if the candidate bounding box crosses, touches, or straddles any horizontal swimlane split line."""
        c_min_y = candidate_y - padding
        c_max_y = candidate_y + height + padding
        for split_y in lane_splits:
            if c_min_y <= split_y <= c_max_y:
                return True
        return False


def calc_label_dimensions(text: str) -> Tuple[float, float]:
    """Calculates realistic visual dimensions for a text label based on character count."""
    if not text:
        return 70.0, 20.0
    clean = text.strip()
    # Standard BPMN font character width is ~7.5px with 16px horizontal padding
    width = max(70.0, min(170.0, len(clean) * 7.5 + 16.0))
    height = 20.0
    return round(width, 1), round(height, 1)


def generate_flow_waypoints(
    normalized_flows: List[Dict[str, Any]],
    node_positions: Dict[str, Dict[str, Any]],
    forward_out_flows: Dict[str, List[str]],
    is_multi_actor: bool,
    swimlane_layout: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Computes standard orthogonal sequence-flow waypoints with:
    - Fix 2 inflection point staggering for multiple outgoing gateway branches
    - Dynamic obstacle-aware backward loop routing around vertically aligned shapes
    """
    flows_layout: List[Dict[str, Any]] = []

    for flow in normalized_flows:
        src_id = flow["from"]
        tgt_id = flow["to"]
        src = node_positions.get(src_id)
        tgt = node_positions.get(tgt_id)

        if not src or not tgt:
            continue

        waypoints: List[Tuple[float, float]] = []

        src_exit_x = src["x"] + src["width"]
        src_exit_y = src["center_y"]
        tgt_entry_x = tgt["x"]
        tgt_entry_y = tgt["center_y"]

        # Forward flow
        if abs(src_exit_y - tgt_entry_y) < 5 and src_exit_x < tgt_entry_x:
            waypoints = [
                (src_exit_x, src_exit_y),
                (tgt_entry_x, tgt_entry_y),
            ]
        elif src_exit_x < tgt_entry_x:
            base_mid_x = (src_exit_x + tgt_entry_x) / 2.0
            sibling_flows = forward_out_flows.get(src_id, [])
            if len(sibling_flows) > 1 and flow["id"] in sibling_flows:
                branch_idx = sibling_flows.index(flow["id"])
                stagger_offset = (branch_idx - (len(sibling_flows) - 1) / 2.0) * 18.0
                mid_x = round(base_mid_x + stagger_offset, 1)
            else:
                mid_x = round(base_mid_x, 1)

            waypoints = [
                (src_exit_x, src_exit_y),
                (mid_x, src_exit_y),
                (mid_x, tgt_entry_y),
                (tgt_entry_x, tgt_entry_y),
            ]
        else:
            # Feedback loop / backward flow: dynamic clearance across all intermediate nodes and vertical obstacles
            nodes_under_src = [
                n for n_id, n in node_positions.items()
                if n_id != src_id and (n["x"] - 5.0 <= src["center_x"] <= n["x"] + n["width"] + 5.0) and (n["y"] >= src["y"] + src["height"] - 5.0)
            ]

            min_lx = min(src["center_x"], tgt["center_x"]) - 10.0
            max_lx = max(src["center_x"], tgt["center_x"]) + 10.0
            inter_nodes = [
                n for n in node_positions.values()
                if min_lx <= n["center_x"] <= max_lx and (not is_multi_actor or n.get("lane_id") == src.get("lane_id") or n.get("lane_id") == tgt.get("lane_id"))
            ]
            max_bottom_y = max((n["y"] + n["height"] for n in inter_nodes), default=max(src["y"] + src["height"], tgt["y"] + tgt["height"]))
            loop_y = max_bottom_y + 45.0

            if nodes_under_src:
                # Route around obstacle on the right side
                max_right_x = max(src["x"] + src["width"], max(n["x"] + n["width"] for n in nodes_under_src))
                clear_x = round(max_right_x + 30.0, 1)

                # Ensure pool accommodates clear_x
                if is_multi_actor and swimlane_layout and swimlane_layout.get("pool"):
                    if clear_x > swimlane_layout["pool"]["width"] - 40.0:
                        swimlane_layout["pool"]["width"] = clear_x + 60.0
                        for lane in swimlane_layout.get("lanes", []):
                            lane["width"] = swimlane_layout["pool"]["width"] - POOL_HEADER_WIDTH

                waypoints = [
                    (src["x"] + src["width"], src["center_y"]),
                    (clear_x, src["center_y"]),
                    (clear_x, loop_y),
                    (tgt["center_x"], loop_y),
                    (tgt["center_x"], tgt["y"] + tgt["height"]),
                ]
            else:
                waypoints = [
                    (src["center_x"], src["y"] + src["height"]),
                    (src["center_x"], loop_y),
                    (tgt["center_x"], loop_y),
                    (tgt["center_x"], tgt["y"] + tgt["height"]),
                ]

            if is_multi_actor and swimlane_layout and swimlane_layout.get("pool"):
                pool_bottom = swimlane_layout["pool"]["y"] + swimlane_layout["pool"]["height"]
                if loop_y > pool_bottom - 15.0:
                    swimlane_layout["pool"]["height"] += (loop_y - pool_bottom + 30.0)
                    if swimlane_layout.get("lanes"):
                        swimlane_layout["lanes"][-1]["height"] += (loop_y - pool_bottom + 30.0)

        flows_layout.append({
            "id": flow["id"],
            "from": src_id,
            "to": tgt_id,
            "label": flow["label"],
            "waypoints": waypoints,
        })

    return flows_layout


def adapt_task_positions_for_labels(
    node_positions: Dict[str, Dict[str, Any]],
    normalized_flows: List[Dict[str, Any]],
    is_multi_actor: bool,
    swimlane_layout: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    Task/Branch Position Adaptation Fallback:
    Evaluates whether each condition label has sufficient physical clearance on its
    target-side horizontal entry segment before the arrowhead. If cramped, dynamically
    shifts the target shape (and subsequent downstream topological layers) rightward.
    """
    shifted = False
    
    for flow in normalized_flows:
        lbl = (flow.get("label") or "").strip()
        if not lbl:
            continue
        
        src = node_positions.get(flow["from"])
        tgt = node_positions.get(flow["to"])
        if not src or not tgt:
            continue

        src_exit_x = src["x"] + src["width"]
        tgt_entry_x = tgt["x"]

        # Only forward flows need horizontal space expansion
        if src_exit_x < tgt_entry_x:
            lw, _ = calc_label_dimensions(lbl)
            # Ensure target-side horizontal segment (tgt_entry_x - mid_x) >= lw + 30px
            # which requires total horizontal gap (tgt_entry_x - src_exit_x) >= 2*lw + 70px
            required_gap = (2.0 * lw) + 70.0
            current_gap = tgt_entry_x - src_exit_x

            if current_gap < required_gap:
                delta_x = round(required_gap - current_gap, 1)
                tgt_layer = tgt.get("layer", 0)
                
                # Shift target node and all nodes in layers >= tgt_layer rightward
                for nid, npos in node_positions.items():
                    if npos.get("layer", 0) >= tgt_layer:
                        npos["x"] = round(npos["x"] + delta_x, 1)
                        npos["center_x"] = round(npos["center_x"] + delta_x, 1)
                
                shifted = True

    if shifted and is_multi_actor and swimlane_layout and swimlane_layout.get("pool"):
        max_node_right = max((pos["x"] + pos["width"] for pos in node_positions.values()), default=START_X_SWIMLANE + 200)
        pool_width = max(round(max_node_right + 120.0, 1), 850.0)
        swimlane_layout["pool"]["width"] = pool_width
        for lane in swimlane_layout.get("lanes", []):
            lane["width"] = round(pool_width - POOL_HEADER_WIDTH, 1)

    return shifted


def compute_bpmn_layout(
    tasks: List[Dict[str, Any]],
    events: List[Dict[str, Any]],
    gateways: List[Dict[str, Any]],
    sequence_flows: List[Dict[str, Any]],
    return_lanes: bool = False,
) -> Union[
    Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]],
    Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]
]:
    """
    Computes Left-to-Right (X, Y) coordinates and dimensions for all BPMN nodes,
    orthogonal waypoints for all sequence flows, and swimlane pool/lane geometry
    whenever multiple distinct actors are present.

    Applies the 6-Step Adaptive Visual Layout Loop:
    1. Dynamic local layer step intervals based on condition label lengths.
    2. Generous vertical branch pitch (135px) for multi-branch lanes.
    3. Task and branch position adaptation if condition labels require additional clearance.
    4. Orthogonal waypoint recalculation and channel inflection staggering.
    """
    # 1. Build lookup dictionary of all nodes
    all_nodes: Dict[str, Dict[str, Any]] = {}

    for e in events:
        e_id = e.get("id")
        if not e_id:
            continue
        e_type = "startEvent" if e.get("type") == "start" else "endEvent"
        w, h = ELEMENT_DIMENSIONS[e_type]
        all_nodes[e_id] = {
            "id": e_id,
            "type": e_type,
            "raw_type": e.get("type"),
            "name": e.get("name", e_id),
            "category": "event",
            "width": w,
            "height": h,
        }

    for t in tasks:
        t_id = t.get("id")
        if not t_id:
            continue
        w, h = ELEMENT_DIMENSIONS["task"]
        all_nodes[t_id] = {
            "id": t_id,
            "type": "task",
            "raw_type": "task",
            "name": t.get("name", t_id),
            "actor": t.get("actor", ""),
            "category": "task",
            "width": w,
            "height": h,
        }

    for g in gateways:
        g_id = g.get("id")
        if not g_id:
            continue
        g_type = "exclusiveGateway" if g.get("type") == "exclusive" else "parallelGateway"
        w, h = ELEMENT_DIMENSIONS[g_type]
        all_nodes[g_id] = {
            "id": g_id,
            "type": g_type,
            "raw_type": g.get("type"),
            "name": g.get("condition", g.get("type", "Gateway")),
            "condition": g.get("condition", ""),
            "category": "gateway",
            "width": w,
            "height": h,
        }

    # 2. Build graph adjacency and normalized flows
    adj_out: Dict[str, List[str]] = defaultdict(list)
    adj_in: Dict[str, List[str]] = defaultdict(list)
    normalized_flows: List[Dict[str, Any]] = []

    for idx, f in enumerate(sequence_flows):
        src = f.get("from") or f.get("from_node")
        tgt = f.get("to") or f.get("to_node")
        flow_id = f.get("id") or f"Flow_{src}_{tgt}_{idx+1}"
        label = f.get("label") or ""

        if src in all_nodes and tgt in all_nodes:
            adj_out[src].append(tgt)
            adj_in[tgt].append(src)
            normalized_flows.append({
                "id": flow_id,
                "from": src,
                "to": tgt,
                "label": label,
            })

    # 3. Extract unique actors in order of appearance
    unique_actors: List[str] = []
    actor_canonical_map: Dict[str, str] = {}
    for t in tasks:
        raw = t.get("actor")
        if raw and isinstance(raw, str):
            clean = raw.strip()
            if clean:
                lower = clean.lower()
                if lower not in actor_canonical_map:
                    actor_canonical_map[lower] = clean
                    unique_actors.append(clean)

    is_multi_actor = len(unique_actors) > 1

    # 4. Universal Node-to-Actor and Node-to-Lane Assignment
    node_actor: Dict[str, str] = assign_actors_to_flow_nodes(all_nodes, normalized_flows, unique_actors)
    actor_to_lane_id: Dict[str, str] = {}
    if is_multi_actor:
        for idx, act in enumerate(unique_actors):
            safe_name = make_safe_id(act)
            actor_to_lane_id[act] = f"Lane_{idx + 1}_{safe_name}"

    # 5. Identify feedback/back-edges (directed cycles) via standard 3-state DFS
    start_node_ids = [n_id for n_id, n in all_nodes.items() if n["type"] == "startEvent"]
    if not start_node_ids:
        start_node_ids = [n_id for n_id in all_nodes.keys() if len(adj_in[n_id]) == 0]
    if not start_node_ids and all_nodes:
        start_node_ids = [next(iter(all_nodes.keys()))]

    WHITE, GRAY, BLACK = 0, 1, 2
    dfs_state: Dict[str, int] = {nid: WHITE for nid in all_nodes}
    back_edges: Set[str] = set()

    def dfs_cycle_detect(curr: str) -> None:
        dfs_state[curr] = GRAY
        for flow in normalized_flows:
            if flow["from"] == curr:
                tgt = flow["to"]
                if dfs_state.get(tgt) == GRAY:
                    back_edges.add(flow["id"])
                elif dfs_state.get(tgt) == WHITE:
                    dfs_cycle_detect(tgt)
        dfs_state[curr] = BLACK

    for s_id in start_node_ids:
        if dfs_state.get(s_id) == WHITE:
            dfs_cycle_detect(s_id)
    for n_id in all_nodes:
        if dfs_state.get(n_id) == WHITE:
            dfs_cycle_detect(n_id)

    # 6. Assign topological layers (X rank) via relaxation loop (excluding back-edges)
    node_layer: Dict[str, int] = {s_id: 0 for s_id in start_node_ids}

    changed = True
    iterations = 0
    max_iterations = max(len(all_nodes) * 2, 10)

    while changed and iterations < max_iterations:
        changed = False
        iterations += 1
        for flow in normalized_flows:
            if flow["id"] in back_edges:
                continue

            u, v = flow["from"], flow["to"]
            if u in node_layer:
                new_layer = node_layer[u] + 1
                if v not in node_layer or node_layer[v] < new_layer:
                    node_layer[v] = new_layer
                    changed = True

    for n_id in all_nodes:
        if n_id not in node_layer:
            node_layer[n_id] = 0

    # 7. Adaptive Local Layer Spacing Calculation
    max_layer = max(node_layer.values(), default=0)
    step_spacing: Dict[int, float] = {}
    
    for l in range(max_layer):
        flows_in_step = [
            f for f in normalized_flows 
            if node_layer.get(f["from"]) == l and node_layer.get(f["to"]) == l + 1 and f["id"] not in back_edges
        ]
        max_lbl_len = max((len(f.get("label") or "") for f in flows_in_step), default=0)
        if max_lbl_len > 0:
            lbl_w, _ = calc_label_dimensions("A" * max_lbl_len)
            # Ensure target-side horizontal segment can easily host condition label
            step_spacing[l] = max(260.0, 100.0 + (2.0 * lbl_w) + 60.0)
        else:
            step_spacing[l] = 200.0 if is_multi_actor else 190.0

    start_x = START_X_SWIMLANE if is_multi_actor else START_X_DEFAULT
    layer_x_pos: Dict[int, float] = {0: float(start_x)}
    for l in range(1, max_layer + 1):
        layer_x_pos[l] = layer_x_pos[l - 1] + step_spacing.get(l - 1, 200.0)

    # 8. Compute Node (X, Y) Coordinates
    node_positions: Dict[str, Dict[str, Any]] = {}
    swimlane_layout: Dict[str, Any] = {
        "is_multi_actor": is_multi_actor,
        "unique_actors": unique_actors,
        "pool": None,
        "lanes": [],
        "node_to_lane": {},
        "node_to_actor": node_actor,
    }

    if is_multi_actor:
        lane_layer_nodes: Dict[str, Dict[int, List[str]]] = defaultdict(lambda: defaultdict(list))
        for n_id in all_nodes:
            act = node_actor.get(n_id, unique_actors[0])
            l_id = actor_to_lane_id[act]
            layer = node_layer[n_id]
            lane_layer_nodes[l_id][layer].append(n_id)

        # Dynamic lane heights scaled to branching density (135px vertical pitch)
        lane_heights: Dict[str, float] = {}
        for act in unique_actors:
            l_id = actor_to_lane_id[act]
            max_concurrent = max((len(nds) for nds in lane_layer_nodes[l_id].values()), default=1)
            if max_concurrent <= 1:
                lane_heights[l_id] = BASE_LANE_HEIGHT
            else:
                lane_heights[l_id] = max(BASE_LANE_HEIGHT, 80.0 + (max_concurrent * 135.0))

        lane_y_start: Dict[str, float] = {}
        curr_y = float(POOL_START_Y)
        for act in unique_actors:
            l_id = actor_to_lane_id[act]
            lane_y_start[l_id] = curr_y
            curr_y += lane_heights[l_id]
        total_pool_height = curr_y - float(POOL_START_Y)

        for n_id, node_data in all_nodes.items():
            act = node_actor.get(n_id, unique_actors[0])
            l_id = actor_to_lane_id[act]
            ly = lane_y_start[l_id]
            lh = lane_heights[l_id]
            l_center_y = ly + (lh / 2.0)

            layer = node_layer[n_id]
            concurrent_group = lane_layer_nodes[l_id][layer]
            if len(concurrent_group) <= 1:
                cy = l_center_y
            else:
                idx_in_grp = concurrent_group.index(n_id)
                spacing = 135.0
                offset = (idx_in_grp - (len(concurrent_group) - 1) / 2.0) * spacing
                cy = l_center_y + offset

            cx = layer_x_pos[layer]
            w = node_data["width"]
            h = node_data["height"]
            x = round(cx - (w / 2.0), 1)
            y = round(cy - (h / 2.0), 1)

            node_positions[n_id] = {
                **node_data,
                "layer": layer,
                "x": x,
                "y": y,
                "width": w,
                "height": h,
                "center_x": round(cx, 1),
                "center_y": round(cy, 1),
                "lane_id": l_id,
                "actor": act,
            }

        max_node_right = max((pos["x"] + pos["width"] for pos in node_positions.values()), default=START_X_SWIMLANE + 200)
        pool_width = max(round(max_node_right + 120.0, 1), 850.0)

        lanes_info: List[Dict[str, Any]] = []
        for act in unique_actors:
            l_id = actor_to_lane_id[act]
            lane_node_ids = [nid for nid, a in node_actor.items() if a == act]
            lane_node_ids.sort(key=lambda nid: (node_layer.get(nid, 0), node_positions[nid]["y"]))

            lanes_info.append({
                "id": l_id,
                "name": act,
                "actor": act,
                "x": round(POOL_START_X + POOL_HEADER_WIDTH, 1),
                "y": round(lane_y_start[l_id], 1),
                "width": round(pool_width - POOL_HEADER_WIDTH, 1),
                "height": round(lane_heights[l_id], 1),
                "flow_node_refs": lane_node_ids,
            })

        swimlane_layout["pool"] = {
            "id": "Participant_1",
            "name": "",
            "x": round(POOL_START_X, 1),
            "y": round(POOL_START_Y, 1),
            "width": round(pool_width, 1),
            "height": round(total_pool_height, 1),
        }
        swimlane_layout["lanes"] = lanes_info
        swimlane_layout["node_to_lane"] = {nid: actor_to_lane_id[node_actor[nid]] for nid in all_nodes}

    else:
        # Single-actor layout
        layers: Dict[int, List[str]] = defaultdict(list)
        for n_id, layer in node_layer.items():
            layers[layer].append(n_id)

        for layer in sorted(layers.keys()):
            layer_nodes = layers[layer]
            num_nodes = len(layer_nodes)
            total_height = (num_nodes - 1) * BRANCH_Y_SPACING
            y_start = BASE_Y - (total_height / 2.0)

            for idx, n_id in enumerate(layer_nodes):
                node_data = all_nodes[n_id]
                cx = layer_x_pos[layer]
                cy = y_start + (idx * BRANCH_Y_SPACING)
                w = node_data["width"]
                h = node_data["height"]
                x = round(cx - (w / 2.0), 1)
                y = round(cy - (h / 2.0), 1)

                node_positions[n_id] = {
                    **node_data,
                    "layer": layer,
                    "x": x,
                    "y": y,
                    "width": w,
                    "height": h,
                    "center_x": round(cx, 1),
                    "center_y": round(cy, 1),
                    "lane_id": None,
                    "actor": node_actor.get(n_id, ""),
                }

    # 9. Precompute forward branching for waypoint inflection staggering
    forward_out_flows: Dict[str, List[str]] = defaultdict(list)
    for flow in normalized_flows:
        src = node_positions.get(flow["from"])
        tgt = node_positions.get(flow["to"])
        if src and tgt:
            src_exit_x = src["x"] + src["width"]
            tgt_entry_x = tgt["x"]
            src_exit_y = src["center_y"]
            tgt_entry_y = tgt["center_y"]
            if src_exit_x < tgt_entry_x and abs(src_exit_y - tgt_entry_y) >= 5:
                forward_out_flows[flow["from"]].append(flow["id"])

    # 10. Run Task / Branch Position Adaptation Fallback
    adapt_task_positions_for_labels(node_positions, normalized_flows, is_multi_actor, swimlane_layout)

    # 11. Compute Orthogonal Sequence Flow Waypoints
    flows_layout = generate_flow_waypoints(
        normalized_flows, node_positions, forward_out_flows, is_multi_actor, swimlane_layout
    )

    if return_lanes:
        return node_positions, flows_layout, swimlane_layout
    return node_positions, flows_layout


def generate_bpmn_xml(
    data: Union[Dict[str, Any], BPMNModelResponse],
    process_id: str = "Process_1",
    process_name: str = "Business Process Model",
) -> str:
    """
    Generates a full, standard-compliant BPMN 2.0 XML string with complete BPMNDI layout.

    When the process model has more than one unique actor:
    - Generates a <bpmn:collaboration> with a <bpmn:participant> (Pool)
    - Generates a <bpmn:laneSet> with one <bpmn:lane> per unique actor
    - Every task is assigned to its actor's lane
    - Every gateway and event is assigned to the lane of the nearest connected task
    - Lane layout in BPMNDI stacks horizontally by actor, with consistent height/spacing
    - BPMNPlane references the Collaboration element

    When the process model has 0 or 1 actor:
    - Generates standard BPMN single-process notation without multi-lane clutter.

    Args:
        data: BPMNModelResponse or dict containing tasks, events, gateways, sequence_flows
        process_id: BPMN process identifier
        process_name: Human-readable name of the process

    Returns:
        A complete XML string valid for bpmn-js Modeler/Viewer and OMG BPMN 2.0 standard.
    """
    if isinstance(data, BPMNModelResponse):
        raw_dict = data.model_dump(by_alias=True)
    else:
        raw_dict = data

    tasks = raw_dict.get("tasks", [])
    events = raw_dict.get("events", [])
    gateways = raw_dict.get("gateways", [])
    sequence_flows = raw_dict.get("sequence_flows", [])

    # Compute diagram coordinates, flow waypoints, and swimlane structure
    nodes_layout, flows_layout, swimlane_layout = compute_bpmn_layout(
        tasks, events, gateways, sequence_flows, return_lanes=True
    )

    is_multi_actor = swimlane_layout.get("is_multi_actor", False)
    collaboration_id = "Collaboration_1"
    participant_id = "Participant_1"

    # Build incoming and outgoing flow mappings for each node
    incoming_flows: Dict[str, List[str]] = defaultdict(list)
    outgoing_flows: Dict[str, List[str]] = defaultdict(list)

    for flow in flows_layout:
        f_id = flow["id"]
        outgoing_flows[flow["from"]].append(f_id)
        incoming_flows[flow["to"]].append(f_id)

    # Build XML document lines
    lines: List[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<bpmn:definitions',
        '  xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"',
        '  xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"',
        '  xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"',
        '  xmlns:di="http://www.omg.org/spec/DD/20100524/DI"',
        '  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"',
        '  id="Definitions_1"',
        '  targetNamespace="http://bpmn.io/schema/bpmn"',
        '  exporter="AI-BPMN-Generator"',
        '  exporterVersion="2.0">',
    ]

    # -------------------------------------------------------------
    # 1. BPMN Collaboration & Participant (Pool) if Multi-Actor
    # -------------------------------------------------------------
    if is_multi_actor:
        lines.append(f'  <bpmn:collaboration id="{escape_xml(collaboration_id)}">')
        lines.append(
            f'    <bpmn:participant id="{escape_xml(participant_id)}" '
            f'name="{escape_xml(process_name)}" '
            f'processRef="{escape_xml(process_id)}" />'
        )
        lines.append('  </bpmn:collaboration>')

    lines.append(f'  <bpmn:process id="{escape_xml(process_id)}" name="{escape_xml(process_name)}" isExecutable="false">')

    # -------------------------------------------------------------
    # 2. BPMN LaneSet & Lanes with flowNodeRefs (if Multi-Actor)
    # -------------------------------------------------------------
    if is_multi_actor and swimlane_layout.get("lanes"):
        lines.append('    <bpmn:laneSet id="LaneSet_1">')
        for lane in swimlane_layout["lanes"]:
            l_id = lane["id"]
            l_name = lane["name"]
            lines.append(f'      <bpmn:lane id="{escape_xml(l_id)}" name="{escape_xml(l_name)}">')
            for ref in lane.get("flow_node_refs", []):
                lines.append(f'        <bpmn:flowNodeRef>{escape_xml(ref)}</bpmn:flowNodeRef>')
            lines.append('      </bpmn:lane>')
        lines.append('    </bpmn:laneSet>')

    # -------------------------------------------------------------
    # 3. Process Flow Elements (Events, Tasks, Gateways, Flows)
    # -------------------------------------------------------------
    # Start Events
    for e in events:
        e_id = e.get("id")
        if e.get("type") == "start" and e_id in nodes_layout:
            name = escape_xml(e.get("name", ""))
            lines.append(f'    <bpmn:startEvent id="{escape_xml(e_id)}" name="{name}">')
            for out_f in outgoing_flows.get(e_id, []):
                lines.append(f'      <bpmn:outgoing>{escape_xml(out_f)}</bpmn:outgoing>')
            lines.append('    </bpmn:startEvent>')

    # Tasks / Activities
    for t in tasks:
        t_id = t.get("id")
        if t_id in nodes_layout:
            name = escape_xml(t.get("name", ""))
            lines.append(f'    <bpmn:task id="{escape_xml(t_id)}" name="{name}">')
            for in_f in incoming_flows.get(t_id, []):
                lines.append(f'      <bpmn:incoming>{escape_xml(in_f)}</bpmn:incoming>')
            for out_f in outgoing_flows.get(t_id, []):
                lines.append(f'      <bpmn:outgoing>{escape_xml(out_f)}</bpmn:outgoing>')
            lines.append('    </bpmn:task>')

    # Gateways (Exclusive & Parallel)
    for g in gateways:
        g_id = g.get("id")
        if g_id in nodes_layout:
            g_type = g.get("type", "exclusive")
            tag_name = "bpmn:exclusiveGateway" if g_type == "exclusive" else "bpmn:parallelGateway"
            name = escape_xml(g.get("condition", g.get("type", "Gateway")))
            lines.append(f'    <{tag_name} id="{escape_xml(g_id)}" name="{name}">')
            for in_f in incoming_flows.get(g_id, []):
                lines.append(f'      <bpmn:incoming>{escape_xml(in_f)}</bpmn:incoming>')
            for out_f in outgoing_flows.get(g_id, []):
                lines.append(f'      <bpmn:outgoing>{escape_xml(out_f)}</bpmn:outgoing>')
            lines.append(f'    </{tag_name}>')

    # End Events
    for e in events:
        e_id = e.get("id")
        if e.get("type") == "end" and e_id in nodes_layout:
            name = escape_xml(e.get("name", ""))
            lines.append(f'    <bpmn:endEvent id="{escape_xml(e_id)}" name="{name}">')
            for in_f in incoming_flows.get(e_id, []):
                lines.append(f'      <bpmn:incoming>{escape_xml(in_f)}</bpmn:incoming>')
            lines.append('    </bpmn:endEvent>')

    # Sequence Flows
    for flow in flows_layout:
        f_id = flow["id"]
        src = flow["from"]
        tgt = flow["to"]
        label = flow.get("label") or ""
        name_attr = f' name="{escape_xml(label)}"' if label else ""
        lines.append(
            f'    <bpmn:sequenceFlow id="{escape_xml(f_id)}"{name_attr} sourceRef="{escape_xml(src)}" targetRef="{escape_xml(tgt)}" />'
        )

    lines.append('  </bpmn:process>')

    # -------------------------------------------------------------
    # 4. BPMNDI Diagram Interchange (Visual Layout)
    # -------------------------------------------------------------
    plane_element = collaboration_id if is_multi_actor else process_id

    lines.append('  <bpmndi:BPMNDiagram id="BPMNDiagram_1">')
    lines.append(f'    <bpmndi:BPMNPlane id="BPMNPlane_1" bpmnElement="{escape_xml(plane_element)}">')

    # Initialize OccupancyTracker for dynamic collision-free spatial resolution
    occupancy = OccupancyTracker()

    # Register all node shapes in the spatial tracker
    for n_id, n_pos in nodes_layout.items():
        occupancy.add_box(n_id, n_pos["category"], n_pos["x"], n_pos["y"], n_pos["width"], n_pos["height"])

    # Register all sequence flow segments in the spatial tracker
    for flow in flows_layout:
        wps = flow["waypoints"]
        for i in range(len(wps) - 1):
            occupancy.add_segment(flow["id"], wps[i], wps[i + 1])

    # 4.1 BPMNShape for Participant (Pool) if Multi-Actor
    if is_multi_actor and swimlane_layout.get("pool"):
        pool = swimlane_layout["pool"]
        lines.append(f'      <bpmndi:BPMNShape id="{participant_id}_di" bpmnElement="{participant_id}" isHorizontal="true">')
        lines.append(f'        <dc:Bounds x="{pool["x"]}" y="{pool["y"]}" width="{pool["width"]}" height="{pool["height"]}" />')
        lines.append('      </bpmndi:BPMNShape>')

    # 4.2 BPMNShape for each Lane if Multi-Actor
    if is_multi_actor and swimlane_layout.get("lanes"):
        for lane in swimlane_layout["lanes"]:
            l_id = lane["id"]
            lines.append(f'      <bpmndi:BPMNShape id="{escape_xml(l_id)}_di" bpmnElement="{escape_xml(l_id)}" isHorizontal="true">')
            lines.append(f'        <dc:Bounds x="{lane["x"]}" y="{lane["y"]}" width="{lane["width"]}" height="{lane["height"]}" />')
            lines.append('      </bpmndi:BPMNShape>')

    # 4.3 BPMNShape for every flow node (Events, Tasks, Gateways)
    for n_id, n_pos in nodes_layout.items():
        x = n_pos["x"]
        y = n_pos["y"]
        w = n_pos["width"]
        h = n_pos["height"]

        lines.append(f'      <bpmndi:BPMNShape id="{escape_xml(n_id)}_di" bpmnElement="{escape_xml(n_id)}">')
        lines.append(f'        <dc:Bounds x="{x}" y="{y}" width="{w}" height="{h}" />')

        # External label placement below diamond/circle
        if n_pos["category"] in ("event", "gateway") and n_pos.get("name"):
            lw = w + 40.0
            lh = 20.0
            # Preferred: centered below shape (standard human-readable convention)
            candidates = [
                (round(x - 20.0, 1), round(y + h + 8.0, 1)),   # Preferred: below
                (round(x - 20.0, 1), round(y + h + 18.0, 1)),  # Alt 1: slightly lower
                (round(x - 20.0, 1), round(y - 25.0, 1)),      # Alt 2: above shape if bottom blocked
            ]

            chosen_lx, chosen_ly = candidates[0]
            for cand_x, cand_y in candidates:
                if not occupancy.is_box_colliding(cand_x, cand_y, lw, lh, ignore_ids={n_id}):
                    chosen_lx, chosen_ly = cand_x, cand_y
                    break

            occupancy.add_box(f"{n_id}_label", "label", chosen_lx, chosen_ly, lw, lh)
            lines.append('        <bpmndi:BPMNLabel>')
            lines.append(f'          <dc:Bounds x="{chosen_lx}" y="{chosen_ly}" width="{lw}" height="{lh}" />')
            lines.append('        </bpmndi:BPMNLabel>')

        lines.append('      </bpmndi:BPMNShape>')

    # Extract internal swimlane boundary splits to enforce 100% single-lane containment for labels
    lane_splits: List[float] = []
    if is_multi_actor and swimlane_layout.get("lanes"):
        lane_splits = [float(lane["y"]) for lane in swimlane_layout["lanes"][1:]]

    # 4.4 BPMNEdge for every sequence flow with Target-Side Flow-Associated Label Placement
    for flow in flows_layout:
        f_id = flow["id"]
        lines.append(f'      <bpmndi:BPMNEdge id="{escape_xml(f_id)}_di" bpmnElement="{escape_xml(f_id)}">')
        for wx, wy in flow["waypoints"]:
            lines.append(f'        <di:waypoint x="{wx}" y="{wy}" />')

        if flow.get("label") and len(flow["waypoints"]) >= 2:
            wps = flow["waypoints"]
            lbl_text = str(flow["label"]).strip()
            lw, lh = calc_label_dimensions(lbl_text)

            candidates: List[Tuple[float, float]] = []

            # 2-point straight horizontal flow: place near target arrowhead / centered on flow
            if len(wps) == 2:
                candidates = [
                    (round((wps[0][0] + wps[1][0]) / 2.0 - lw / 2.0, 1), round(wps[0][1] - lh - 4.0, 1)),  # Preferred: centered above flow
                    (round(wps[1][0] - lw - 14.0, 1), round(wps[0][1] - lh - 4.0, 1)),                     # Alt 1: near target arrowhead above
                    (round((wps[0][0] + wps[1][0]) / 2.0 - lw / 2.0, 1), round(wps[0][1] + 6.0, 1)),       # Alt 2: below flow
                ]
            # 4-point forward orthogonal flow: place along target-side horizontal entry segment leading into arrowhead
            elif len(wps) == 4 and abs(wps[0][1] - wps[1][1]) < 1e-3:
                # Target-side entry segment is (wps[2][0], wps[2][1]) -> (wps[3][0], wps[3][1])
                x_mid = wps[2][0]
                x_tgt = wps[3][0]
                y_tgt = wps[3][1]
                x_src = wps[0][0]
                y_src = wps[0][1]

                candidates = [
                    (round((x_mid + x_tgt) / 2.0 - lw / 2.0, 1), round(y_tgt - lh - 4.0, 1)),  # Preferred: centered above target entry segment
                    (round(x_tgt - lw - 14.0, 1), round(y_tgt - lh - 4.0, 1)),                 # Alt 1: near target arrowhead
                    (round((x_mid + x_tgt) / 2.0 - lw / 2.0, 1), round(y_tgt + 6.0, 1)),       # Alt 2: below target entry segment
                    (round((x_src + x_mid) / 2.0 - lw / 2.0, 1), round(y_src - lh - 4.0, 1)),  # Alt 3: above source exit segment
                    (round((x_src + x_mid) / 2.0 - lw / 2.0, 1), round(y_src + 6.0, 1)),       # Alt 4: below source exit segment
                    (round(x_mid + 8.0, 1), round((y_src + y_tgt) / 2.0 - lh / 2.0, 1)),        # Alt 5: beside vertical segment
                ]
            # 4-point backward loop flow: place along return channel
            elif len(wps) == 4 and abs(wps[0][0] - wps[1][0]) < 1e-3:
                candidates = [
                    (round((wps[1][0] + wps[2][0]) / 2.0 - lw / 2.0, 1), round(wps[1][1] - lh - 4.0, 1)),  # Preferred: above return line
                    (round((wps[1][0] + wps[2][0]) / 2.0 - lw / 2.0, 1), round(wps[1][1] + 6.0, 1)),       # Alt 1: below return line
                ]
            else:
                candidates = [
                    (round((wps[0][0] + wps[-1][0]) / 2.0 - lw / 2.0, 1), round(min(wps[0][1], wps[-1][1]) - lh - 4.0, 1)),
                ]

            chosen_lx, chosen_ly = candidates[0]
            for cand_x, cand_y in candidates:
                if not occupancy.is_box_colliding(cand_x, cand_y, lw, lh, ignore_ids={f_id}) and not OccupancyTracker.is_crossing_lane_boundary(cand_y, lh, lane_splits):
                    chosen_lx, chosen_ly = cand_x, cand_y
                    break

            occupancy.add_box(f"{f_id}_label", "label", chosen_lx, chosen_ly, lw, lh)
            lines.append('        <bpmndi:BPMNLabel>')
            lines.append(f'          <dc:Bounds x="{chosen_lx}" y="{chosen_ly}" width="{lw}" height="{lh}" />')
            lines.append('        </bpmndi:BPMNLabel>')

        lines.append('      </bpmndi:BPMNEdge>')

    lines.append('    </bpmndi:BPMNPlane>')
    lines.append('  </bpmndi:BPMNDiagram>')
    lines.append('</bpmn:definitions>')

    return "\n".join(lines)


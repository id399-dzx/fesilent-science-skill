"""Resolve explicit back-to-front relationships without modifying path geometry."""
from bisect import bisect_right
from collections import defaultdict
import heapq


def resolve_order(objects, relations, text_orders):
    if not isinstance(relations, list):
        raise ValueError("occlusions must be an array")
    if not relations:
        return objects, []
    order = sorted(objects, key=lambda item: item["paint_order"])
    by_id = {item["id"]: item for item in order}
    positions = {item["id"]: index for index, item in enumerate(order)}
    text_orders = sorted(text_orders)
    bands = {ident: bisect_right(text_orders, item["paint_order"]) for ident, item in by_id.items()}
    subjects = defaultdict(list)
    for item in order:
        subjects[item["semantic_id"]].append(item["id"])

    def members(target):
        if not isinstance(target, str):
            raise ValueError("Occlusion targets must be object or semantic IDs")
        group = subjects.get(target, [])
        if target in by_id:
            if group and group != [target]:
                raise ValueError(f"Ambiguous occlusion target: {target}")
            return [target]
        if not group:
            raise ValueError(f"Unknown occlusion target: {target}")
        return group

    successors = {ident: set() for ident in by_id}
    incoming = dict.fromkeys(by_id, 0)
    resolved = []
    for relation in relations:
        if not isinstance(relation, dict) or set(relation) - {"back", "front", "evidence"}:
            raise ValueError("Occlusion entries use back, front and optional evidence")
        evidence = relation.get("evidence", "")
        if not isinstance(evidence, str):
            raise ValueError("Occlusion evidence must be text")
        back_ids, front_ids = members(relation.get("back")), members(relation.get("front"))
        if set(back_ids) & set(front_ids):
            raise ValueError("Occlusion endpoints share path members")
        for back in back_ids:
            for front in front_ids:
                if bands[back] > bands[front]:
                    raise ValueError(f"Occlusion would move {back} across explicitly stacked live text")
                if front not in successors[back]:
                    successors[back].add(front)
                    incoming[front] += 1
        resolved.append(dict(back=relation["back"], front=relation["front"],
                             back_ids=back_ids, front_ids=front_ids, evidence=evidence))

    ready = [(positions[ident], ident) for ident in incoming if not incoming[ident]]
    heapq.heapify(ready)
    sorted_ids = []
    while ready:
        _, ident = heapq.heappop(ready)
        sorted_ids.append(ident)
        for successor in successors[ident]:
            incoming[successor] -= 1
            if not incoming[successor]:
                heapq.heappush(ready, (positions[successor], successor))
    if len(sorted_ids) != len(order):
        raise ValueError("Occlusion relations contain a cycle")

    # Keep the original numeric slots and geometry. Rehash updated objects
    # in the compiler after the ordering is frozen.
    return [dict(by_id[ident], paint_order=slot["paint_order"])
            for slot, ident in zip(order, sorted_ids)], resolved

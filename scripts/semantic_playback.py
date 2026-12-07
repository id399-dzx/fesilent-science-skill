"""Schedule visible styles by semantic subject, independently of final paint order."""

ROLE_STAGE = {
    'outline': 0, 'structural_line': 0, 'internal_line': 0,
    'silhouette': 1, 'base_fill': 1, 'color_region': 1,
    'secondary_fill': 1, 'accent_fill': 1,
    'shadow': 2, 'highlight': 2, 'gradient_patch': 2,
    'feature': 3, 'particle': 3, 'annotation': 4, 'connector': 4, 'arrow': 4,
}


def visible_actions(objects, *, legacy=False):
    """Show structure first, then style in dependency order without restacking."""
    by_id = {o['id']: o for o in objects}
    owners = list(dict.fromkeys(o['semantic_id'] for o in objects))
    visited, actions = set(), []

    def contour(o):
        common = dict(object_ids=[o['id']], semantic_id=o['semantic_id'], role=o['role'])
        actions.append(dict(id='contour-' + o['id'], action='reveal-contours',
                            draft_style={'stroke': {'type': 'solid', 'color': '#B7AFC1',
                                         'width': .7, 'opacity': .58}, 'fill': {'type': 'none'}}, **common))

    def emit(o):
        if o['id'] in visited:
            return
        for dep in o['dependencies']:
            emit(by_id[dep])
        visited.add(o['id'])
        common = dict(object_ids=[o['id']], semantic_id=o['semantic_id'], role=o['role'])
        if legacy and o['closed']:
            contour(o)
        actions.append(dict(id='style-' + o['id'], action='apply-final-style', **common))

    if not legacy:
        # Complete the line drawing before applying final styles. Stroke-only
        # paths use the same temporary appearance so their final dependencies
        # can still be scheduled normally.
        owner_position = {owner: i for i, owner in enumerate(owners)}
        for o in sorted(objects, key=lambda v: (owner_position[v['semantic_id']],
                                                 not v['closed'], v['paint_order'])):
            if ROLE_STAGE[o['role']] <= 1 or o['closed'] or o['role'] in {'connector', 'arrow'}:
                contour(o)
    for owner in owners:
        for o in sorted((v for v in objects if v['semantic_id'] == owner),
                        key=lambda v: (ROLE_STAGE[v['role']], v['paint_order'])):
            emit(o)
    return actions

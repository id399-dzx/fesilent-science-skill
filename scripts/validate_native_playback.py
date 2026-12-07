"""Check immutable native scene and semantic playback before connecting to Illustrator."""
import argparse
from pathlib import Path
from compile_native_illustrator_scene import canonical_hash, read_json, validate_dependencies
from semantic_playback import visible_actions


def validate(scene, plan):
    actual = canonical_hash({k:v for k,v in scene.items() if k != 'scene_hash'})
    if actual != scene.get('scene_hash') or actual != plan.get('scene_hash'):
        raise ValueError('Scene hash mismatch')
    presentation = plan.get('presentation')
    if presentation not in {'semantic-object-stages','structure-before-material'}:
        raise ValueError('Recompile legacy native plan before semantic playback')
    validate_dependencies(scene['objects'])
    ids=[a['id'] for a in plan['actions']]
    if len(ids)!=len(set(ids)):
        raise ValueError('Duplicate action IDs')
    expected=visible_actions(scene['objects'], legacy=presentation == 'semantic-object-stages')
    observed=[a for a in plan['actions'] if a['action'] in {'apply-final-style','reveal-contours'}]
    if observed != expected:
        raise ValueError('Visible schedule differs from canonical semantic/dependency plan')
    z=scene['z_order_back_to_front']
    if z != [o['id'] for o in sorted(scene['objects'], key=lambda o:o['paint_order'])]:
        raise ValueError('Final paint order mismatch')
    positions = {ident: index for index, ident in enumerate(z)}
    for relation in scene.get('occlusions', []):
        if any(positions[back] >= positions[front]
               for back in relation['back_ids'] for front in relation['front_ids']):
            raise ValueError('Final paint order violates an occlusion relation')
    actions=plan['actions']
    allowed={'create-transient','materialize-hidden','establish-paint-order','reveal-contours',
             'apply-final-style','remove-transient','group-safe-contiguous','restore-live-text','audit'}
    if any(a['action'] not in allowed for a in actions):
        raise ValueError('Unknown playback operation')
    pre=[a for a in actions if a['action'] in {'materialize-hidden','establish-paint-order'}]
    if [a['action'] for a in pre]!=['materialize-hidden','establish-paint-order'] or any(a['object_ids']!=z for a in pre):
        raise ValueError('Hidden materialization/paint order contract violated')
    if actions.index(pre[-1]) >= actions.index(observed[0]):
        raise ValueError('Paint order must be frozen before visible playback')
    if [a['action'] for a in actions[-2:]] != ['restore-live-text','audit']:
        raise ValueError('Final text/audit gate missing')
    expected_groups={g['semantic_id']:g['member_ids'] for g in scene['semantic_groups'] if g['physical_group_allowed']}
    group_actions=[a for a in actions if a['action']=='group-safe-contiguous']
    if len(group_actions)!=len(expected_groups) or any(expected_groups.get(a.get('semantic_id'))!=a['object_ids'] for a in group_actions):
        raise ValueError('Physical grouping differs from safe scene groups')
    transient_ids=[t['id'] for t in plan['transient_objects']]
    if len(transient_ids)!=len(set(transient_ids)) or set(transient_ids)&set(z):
        raise ValueError('Duplicate/colliding transient IDs')
    for op in ('create-transient','remove-transient'):
        operations=[a for a in actions if a['action']==op]
        if (transient_ids and (len(operations)!=1 or operations[0]['object_ids']!=transient_ids)) or (not transient_ids and operations):
            raise ValueError('Transient creation/cleanup mismatch')
    return {'status':'PASS','actions':len(actions),'objects':len(z)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scene',type=Path,required=True);p.add_argument('--plan',type=Path,required=True)
    a=p.parse_args();print(validate(read_json(a.scene),read_json(a.plan)))

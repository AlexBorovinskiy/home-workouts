"""MUSCLE-06 group 2 (shoulder-girdle silhouette, Trainer #8148193616 / Lead #8149939879 order) and group 3
(scapular stabilizers): textbook candidate landmarks and slot needs. No coordinates; attachments not_confirmed.
Sources: StatPearls NBK537216 (extrinsic back muscles), NBK482410 (upper limb muscles), NBK537056 (deltoid),
NBK538321 (thorax muscles) - see build_registry.SOURCES."""
from slots_group1 import SLOTS, BONE_ALIASES

# bones referenced; those without a known player slot are listed as missing (ask Lead/Nord)
NEEDED = ['occiput', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7', 'sternum', 'clavicle_L', 'clavicle_R', 'scapula_L', 'scapula_R',
          'humerus_L', 'humerus_R'] + [f'T{i}' for i in range(1, 13)] + ['L1', 'L2', 'L3', 'L4', 'L5', 'sacrum', 'hip_L', 'hip_R'] \
         + [f'rib{i}_{s}' for i in range(1, 13) for s in 'LR']

LANDMARKS = {
 'group2': [
  ('trapezius.descending', 'origin', ['occiput', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6'], 'superior nuchal line, external occipital protuberance, nuchal ligament'),
  ('trapezius.descending', 'insertion', ['clavicle'], 'lateral third of clavicle'),
  ('trapezius.transverse', 'origin', ['C7', 'T1', 'T2', 'T3'], 'spinous processes C7-T3'),
  ('trapezius.transverse', 'insertion', ['scapula'], 'acromion and spine of scapula'),
  ('trapezius.ascending', 'origin', ['T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12'], 'spinous processes T4-T12'),
  ('trapezius.ascending', 'insertion', ['scapula'], 'medial end of the scapular spine'),
  ('latissimus_dorsi', 'origin', ['T7', 'T8', 'T9', 'T10', 'T11', 'T12', 'L1', 'L2', 'L3', 'L4', 'L5', 'sacrum', 'hip'], 'spinous T7-T12, via TLF to lumbar/sacral spines, posterior iliac crest'),
  ('latissimus_dorsi', 'origin', ['rib9', 'rib10', 'rib11', 'rib12'], 'lower ribs (variable count)'),
  ('latissimus_dorsi', 'origin_variant', ['scapula'], 'inferior angle slip (variable)'),
  ('latissimus_dorsi', 'insertion', ['humerus'], 'floor of the intertubercular groove'),
  ('deltoid.clavicular', 'origin', ['clavicle'], 'lateral third of clavicle'),
  ('deltoid.acromial', 'origin', ['scapula'], 'acromion'),
  ('deltoid.spinal', 'origin', ['scapula'], 'spine of scapula'),
  ('deltoid', 'insertion', ['humerus'], 'deltoid tuberosity'),
  ('pectoralis_major.clavicular', 'origin', ['clavicle'], 'medial half of clavicle'),
  ('pectoralis_major.sternocostal', 'origin', ['sternum', 'rib1', 'rib2', 'rib3', 'rib4', 'rib5', 'rib6'], 'sternum and costal cartilages 1-6'),
  ('pectoralis_major.abdominal', 'origin', [], 'rectus sheath (abdominal wall = Lead): interface only'),
  ('pectoralis_major', 'insertion', ['humerus'], 'lateral lip of the intertubercular groove'),
 ],
 'group3': [
  ('serratus_anterior', 'origin', [f'rib{i}' for i in range(1, 10)], 'outer surfaces of ribs 1-8/9 (variable)'),
  ('serratus_anterior', 'insertion', ['scapula'], 'costal surface of the medial border'),
  ('rhomboid_minor', 'origin', ['C7', 'T1'], 'spinous processes C7-T1, nuchal ligament'),
  ('rhomboid_major', 'origin', ['T2', 'T3', 'T4', 'T5'], 'spinous processes T2-T5'),
  ('rhomboids', 'insertion', ['scapula'], 'medial border of scapula'),
  ('levator_scapulae', 'origin', ['C1', 'C2', 'C3', 'C4'], 'transverse processes C1-C4'),
  ('levator_scapulae', 'insertion', ['scapula'], 'superior angle / upper medial border'),
  ('pectoralis_minor', 'origin', ['rib3', 'rib4', 'rib5'], 'ribs 3-5'),
  ('pectoralis_minor', 'insertion', ['scapula'], 'coracoid process'),
  ('subclavius', 'origin', ['rib1'], 'first rib and cartilage'),
  ('subclavius', 'insertion', ['clavicle'], 'inferior surface of clavicle'),
 ]}

def slot_status():
    known, missing = [], []
    for b in NEEDED: (known if BONE_ALIASES.get(b, b) in SLOTS else missing).append(b)
    return dict(known=known, missing=missing)

if __name__ == '__main__':
    st = slot_status(); print('known', len(st['known']), 'missing', st['missing'])

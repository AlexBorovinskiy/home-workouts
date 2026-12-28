"""MUSCLE-06 group 1 (erector spinae, multifidus, quadratus lumborum, thoracolumbar fascia):
player slot ids and textbook landmark list. No coordinates. Slot ids from Codex Lead #8150411352
(player indices; thoracic part of the bank is string-sorted: T1 is followed by T10)."""

SLOTS = {
    'L1': 102, 'L2': 103, 'L3': 104, 'L4': 105, 'L5': 106, 'sacrum': 107,
    'T10': 109, 'T11': 110, 'T12': 111,
    'hip_L': 127, 'hip_R': 128,
    'rib10_L': 135, 'rib10_R': 136, 'rib11_L': 137, 'rib11_R': 138, 'rib12_L': 139, 'rib12_R': 140,
    'clavicle_L': 129, 'scapula_L': 130, 'humerus_L': 42, 'clavicle_R': 131, 'scapula_R': 132, 'humerus_R': 72,
}
SLOT_NOTES = ['T1-T9 and ribs I-IX slot ids not yet listed in the journal: erector spinae / spinalis / semispinalis above T10 pending',
              'lower ribs move with their vertebrae to <4.3e-8 on this track: independent breathing not verified (#8150411352)',
              'fhs label does not establish a single soft-tissue donor or attachments (#8150411352)']

# landmark: (muscle, role, bone key(s), textbook description) — Lead #8150411352 proposes QL first
LANDMARKS = [
  # quadratus lumborum (paired)
  ('quadratus_lumborum', 'origin', ['hip_L', 'hip_R'], 'posterior part of the iliac crest (and iliolumbar ligament, no bone slot)'),
  ('quadratus_lumborum', 'insertion', ['rib12_L', 'rib12_R'], 'inferior border of rib XII, medial half'),
  ('quadratus_lumborum', 'insertion', ['L1', 'L2', 'L3', 'L4'], 'tips of transverse processes L1-L4'),
  # multifidus
  ('multifidus', 'origin', ['sacrum'], 'dorsal surface of the sacrum'),
  ('multifidus', 'origin', ['hip_L', 'hip_R'], 'posterior superior iliac spine region'),
  ('multifidus', 'origin', ['L1', 'L2', 'L3', 'L4', 'L5'], 'mammillary processes of lumbar vertebrae'),
  ('multifidus', 'insertion', ['L1', 'L2', 'L3', 'L4', 'L5', 'T10', 'T11', 'T12'], 'spinous processes 2-4 segments above origin'),
  # erector spinae (lumbar/lower thoracic part within available slots)
  ('erector_spinae', 'common_origin', ['sacrum', 'hip_L', 'hip_R', 'L1', 'L2', 'L3', 'L4', 'L5', 'T11', 'T12'],
   'common tendinous origin: dorsal sacrum, posterior iliac crest, lumbar and lower thoracic spinous processes'),
  ('erector_spinae.iliocostalis', 'insertion', ['rib10_L', 'rib10_R', 'rib11_L', 'rib11_R', 'rib12_L', 'rib12_R'], 'angles of the lower ribs (laterally)'),
  ('erector_spinae.longissimus', 'insertion', ['L1', 'L2', 'L3', 'L4', 'L5', 'T10', 'T11', 'T12'], 'transverse / accessory processes (intermediate column)'),
  ('erector_spinae.spinalis', 'insertion', ['T10', 'T11', 'T12'], 'spinous processes, medial column (upper part pending T1-T9 slots)'),
  # thoracolumbar fascia
  ('thoracolumbar_fascia.posterior_layer', 'attachment', ['L1', 'L2', 'L3', 'L4', 'L5', 'sacrum', 'hip_L', 'hip_R'], 'lumbar and sacral spinous processes, iliac crest'),
  ('thoracolumbar_fascia.middle_layer', 'attachment', ['L1', 'L2', 'L3', 'L4', 'L5', 'rib12_L', 'rib12_R', 'hip_L', 'hip_R'], 'tips of lumbar transverse processes, rib XII, iliac crest'),
  ('thoracolumbar_fascia.interface', 'note', [], 'lateral raphe joins internal oblique / transversus abdominis (abdominal wall = Lead) and latissimus dorsi: shared interface, no geometry here'),
]
STATUS = dict(reconstruction='parametric experimental (Lead #8149939879), attachments not_confirmed', anatomy_decision='pending ACCEPT/REVISE x3 #8149939879')

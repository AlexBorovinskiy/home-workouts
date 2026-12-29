"""MUSCLE-06 group 1 (erector spinae, multifidus, quadratus lumborum, thoracolumbar fascia):
player slot ids and textbook landmark list. No coordinates. Slot ids from Codex Lead #8150411352
(player indices; thoracic part of the bank is string-sorted: T1 is followed by T10)."""

SLOTS = {
    'L1': 102, 'L2': 103, 'L3': 104, 'L4': 105, 'L5': 106, 'sacrum': 107,
    'T1': 108, 'T2': 112, 'T3': 113, 'T4': 114, 'T5': 115, 'T6': 116, 'T7': 117, 'T8': 118, 'T9': 119,
    'T10': 109, 'T11': 110, 'T12': 111,
    'hip_L': 127, 'hip_R': 128,
    'rib1_L': 141, 'rib1_R': 142, 'rib2_L': 143, 'rib2_R': 144, 'rib3_L': 145, 'rib3_R': 146, 'rib4_L': 147, 'rib4_R': 148, 'rib5_L': 149, 'rib5_R': 150, 'rib6_L': 151, 'rib6_R': 152, 'rib7_L': 153, 'rib7_R': 154, 'rib8_L': 155, 'rib8_R': 156, 'rib9_L': 157, 'rib9_R': 158, 
    'rib10_L': 135, 'rib10_R': 136, 'rib11_L': 137, 'rib11_R': 138, 'rib12_L': 139, 'rib12_R': 140,
    'C1': 120, 'C2': 121, 'C3': 122, 'C4': 123, 'C5': 124, 'C6': 125, 'C7': 126, 'sternum': 159, 'skull': 134,
    'capitate_L': 45, 'hamate_L': 46, 'lunate_L': 47, 'trapezoid_L': 48, 'pisiform_L': 49, 'triquetrum_L': 50, 'scaphoid_L': 51, 'trapezium_L': 52, 'mc1_L': 53, 'mc2_L': 54, 'mc3_L': 55, 'mc4_L': 56, 'mc5_L': 57, 'pp1_L': 58, 'pp2_L': 59, 'pp3_L': 60, 'pp4_L': 61, 'pp5_L': 62, 'dp1_L': 63, 'mp2_L': 64, 'mp3_L': 65, 'mp4_L': 66, 'mp5_L': 67, 'dp2_L': 68, 'dp3_L': 69, 'dp4_L': 70, 'dp5_L': 71, 'capitate_R': 75, 'hamate_R': 76, 'lunate_R': 77, 'trapezoid_R': 78, 'pisiform_R': 79, 'triquetrum_R': 80, 'scaphoid_R': 81, 'trapezium_R': 82, 'mc1_R': 83, 'mc2_R': 84, 'mc3_R': 85, 'mc4_R': 86, 'mc5_R': 87, 'pp1_R': 88, 'pp2_R': 89, 'pp3_R': 90, 'pp4_R': 91, 'pp5_R': 92, 'dp1_R': 93, 'mp2_R': 94, 'mp3_R': 95, 'mp4_R': 96, 'mp5_R': 97, 'dp2_R': 98, 'dp3_R': 99, 'dp4_R': 100, 'dp5_R': 101,
    'radius_L': 43, 'ulna_L': 44, 'radius_R': 73, 'ulna_R': 74,
    'clavicle_L': 129, 'scapula_L': 130, 'humerus_L': 42, 'clavicle_R': 131, 'scapula_R': 132, 'humerus_R': 72,
}
SLOT_NOTES = ['hand: 27 slots per side (Lead #8185738930): carpals capitate..trapezium L 45-52 / R 75-82, metacarpals I-V 53-57 / 83-87, proximal phalanges I-V 58-62 / 88-92, thumb distal 63 / 93, middle II-V 64-67 / 94-97, distal II-V 68-71 / 98-101; one shared hand motion channel (fingers do not move in the squat); thumb has no middle phalanx','radius/ulna L 43/44 (LA2R/LA2U), R 73/74 (RA2R/RA2U), D.objects zero-based, same in C63 and C85 (Lead #8154189636)','C1-C7 = 120-126 (cerv1..cerv7), sternum = 159, skull = 134 (Lead #8153592363); no separate occiput slot: occipital landmarks only as a marked local zone on skull 134',
              'jaw = 133 must never stand in for the occiput, even though on this motion 133 is constant relative to 134 (Lead #8153592363); see FORBIDDEN_SUBSTITUTES','Lead candidate registry group1_candidates_lead.json (blob 515b8c47, #8151553061) is authoritative for QL pairs/regions; its 44 slots equal SLOTS here',
              'named order: slots.json SHA 01164078..., sha256_names() of the same order 3a68d71f... (Nord #8151827076)','T1 = 108, T2-T9 = 112-119, ribs I-IX L/R = 141/142 ... 157/158 (Lead #8150944975, from source names)',
              'pelvis halves 127/128 have identical matrices on C: sides must be pinned by named slot order hash, not track hash (#8150944975, Anatomy #8151386312)',
              'lower ribs move with their vertebrae to <4.3e-8 on this track: independent breathing not verified (#8150411352)',
              'fhs label does not establish a single soft-tissue donor or attachments (#8150411352)']

FORBIDDEN_SLOTS = {'jaw': 133}
FORBIDDEN_SUBSTITUTES = {'occiput': ['jaw']}
BONE_ALIASES = {'occiput': 'skull'}   # occipital zone lives on the skull slot

# landmark: (muscle, role, bone key(s), textbook description) — Lead #8150411352 proposes QL first
LANDMARKS = [   # v1.4: Anatomy #8151386312 REVISE applied; candidate registry, attachments UNKNOWN
  # quadratus lumborum: three fascicle groups, separate anchors per bone end (no common centre)
  ('quadratus_lumborum.iliocostal', 'origin', ['hip_L', 'hip_R'], 'inner lip of the posterior iliac crest (candidate area)'),
  ('quadratus_lumborum.iliocostal', 'insertion', ['rib12_L', 'rib12_R'], 'inferoanterior surface of rib XII; extent not pre-restricted to the medial half'),
  ('quadratus_lumborum.iliolumbar', 'origin', ['hip_L', 'hip_R'], 'inner lip of the iliac crest; iliolumbar ligament is a separate structure, not a bone slot'),
  ('quadratus_lumborum.iliolumbar', 'insertion', ['L2', 'L3', 'L4'], 'inferolateral corner of the transverse process tip'),
  ('quadratus_lumborum.lumbocostal', 'origin', ['L2', 'L3', 'L4'], 'superolateral corner of the transverse process tip'),
  ('quadratus_lumborum.lumbocostal', 'insertion', ['rib12_L', 'rib12_R'], 'inferoanterior surface of rib XII'),
  ('quadratus_lumborum.candidate', 'optional', ['L1'], 'L1 transverse process kept as candidate, boundaries not confirmed'),
  ('quadratus_lumborum.variant', 'optional_unknown', ['T12', 'L5'], 'iliothoracic variant to lateral T12 body and rare L5: optional/UNKNOWN, not built by default'),
  ('transverse_process.neighbours', 'note', ['L2', 'L3', 'L4'], 'on TP: middle layer of TLF at lateral edge/tip mostly posterior; psoas anteromedial; QL corners as above'),
  # multifidus: levels and layers, no uniform span, fascicles may interconnect
  ('multifidus', 'origin', ['sacrum'], 'dorsal surface of the sacrum'),
  ('multifidus', 'origin', ['hip_L', 'hip_R'], 'posterior superior iliac spine region'),
  ('multifidus', 'origin', ['L1', 'L2', 'L3', 'L4', 'L5'], 'mamillary processes'),
  ('multifidus', 'insertion', ['L1', 'L2', 'L3', 'L4', 'L5', 'T10', 'T11', 'T12'], 'spinous processes; span varies by level and layer (not a fixed 2-4)'),
  ('multifidus.deep', 'attachment', ['L1', 'L2', 'L3', 'L4', 'L5'], 'laminae: deep short fascicles'),
  # erector spinae: thoracic and lumbar parts separate
  ('erector_spinae.longissimus_thoracis', 'origin', ['sacrum', 'hip_L', 'hip_R'], 'via the erector spinae aponeurosis (thoracic part)'),
  ('erector_spinae.iliocostalis_lumborum.thoracic_part', 'insertion', ['rib10_L', 'rib10_R', 'rib11_L', 'rib11_R', 'rib12_L', 'rib12_R'], 'angles of the lower ribs'),
  ('erector_spinae.lumbar_fascicles', 'origin', ['L1', 'L2', 'L3', 'L4'], 'accessory and transverse processes; own iliac connections, not all through the common aponeurosis'),
  ('erector_spinae.lumbar_fascicles', 'insertion', ['hip_L', 'hip_R'], 'iliac crest / PSIS region'),
  ('erector_spinae.spinalis', 'attachment', ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12'], 'separate medial thoracic part on spinous processes; no lumbar attachments'),
  # thoracolumbar fascia
  ('thoracolumbar_fascia.posterior_layer', 'attachment', ['L1', 'L2', 'L3', 'L4', 'L5', 'sacrum', 'hip_L', 'hip_R'], 'behind the paraspinal muscles: lumbar and sacral spinous processes, iliac crest'),
  ('thoracolumbar_fascia.middle_layer', 'attachment', ['L1', 'L2', 'L3', 'L4', 'L5', 'rib12_L', 'rib12_R', 'hip_L', 'hip_R'], 'between QL and paraspinals: TP tips/lateral edges, rib XII, iliac crest'),
  ('thoracolumbar_fascia.anterior_layer', 'deferred', [], 'thin anterior layer / QL fascia: deferred (not muscle, no force)'),
  ('thoracolumbar_fascia.lateral_raphe', 'interface', [], 'interface with TrA/IO (Lead) and latissimus dorsi; fascia must not stand in for missing muscle volume'),
]
LANDMARK_SOURCES = ['Phillips et al. DOI 10.1243/09544119JEIM266 PMID 18441751', 'Barker et al. DOI 10.1007/s00586-007-0502-z PMID 17924150',
                    'Macintosh et al. DOI 10.1016/0268-0033(86)90146-4 PMID 23915550', 'Lonnemann et al. DOI 10.1179/jmt.2008.16.4.84E PMID 19771186',
                    'Macintosh & Bogduk DOI 10.1097/00007632-198709000-00004 PMID 3686217', 'Willard et al. 2012 DOI 10.1111/j.1469-7580.2012.01511.x',
                    '(sources as cited by Anatomy #8151386312; topology and variant ranges only, no numeric transfer)']
STATUS = dict(reconstruction='parametric experimental, ACCEPT as experiment (Anatomy #8151386312)', pose='start of C ACCEPT for binding, not neutral',
              group='composition ACCEPT; landmarks REVISE applied v1.4; QL may start experimentally; specific patches UNKNOWN')

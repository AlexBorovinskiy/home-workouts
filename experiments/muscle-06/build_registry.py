"""MUSCLE-06: upper-body muscle registry (above the pelvis), textbook only.

No donor geometry, no coordinates, no physiological parameters. Names follow the shared
vocabulary anatomy-rigged/assets/muscles.json (v2, origin/main) where it has them.
Scope split with Codex Lead (owner, 28.12): Lead keeps pelvis and lower limbs; this registry
covers trunk, thorax, neck, shoulder girdle and upper limbs.
"""
import json, subprocess, sys, hashlib
import slots_group1, group2_candidates, spine_param, fan_param, wrap_param, arm_param, forearm_param, neck_param, hand_param

SOURCES = {
    'SP_BACK': 'StatPearls, Anatomy, Back, NBK539746 https://www.ncbi.nlm.nih.gov/books/NBK539746/',
    'SP_BACKM': 'StatPearls, Anatomy, Back, Muscles, NBK537074 https://www.ncbi.nlm.nih.gov/books/NBK537074/',
    'SP_EXTR': 'StatPearls, Anatomy, Back, Extrinsic Muscles, NBK537216 https://www.ncbi.nlm.nih.gov/books/NBK537216/',
    'SP_THX': 'StatPearls, Anatomy, Thorax, Muscles, NBK538321 https://www.ncbi.nlm.nih.gov/books/NBK538321/',
    'SP_DIA': 'StatPearls, Anatomy, Thorax: Diaphragm, NBK519558 https://www.ncbi.nlm.nih.gov/books/NBK519558/',
    'SP_ULM': 'StatPearls, Shoulder and Upper Limb, Muscles, NBK482410 https://www.ncbi.nlm.nih.gov/books/NBK482410/',
    'SP_RC': 'StatPearls, Anatomy, Rotator Cuff, NBK441844 https://www.ncbi.nlm.nih.gov/books/NBK441844/',
    'SP_DELT': 'StatPearls, Deltoid Muscle, NBK537056 https://www.ncbi.nlm.nih.gov/books/NBK537056/',
    'SP_FAM': 'StatPearls, Forearm Muscles, NBK536975 https://www.ncbi.nlm.nih.gov/books/NBK536975/',
    'SP_FAC': 'StatPearls, Forearm Compartments, NBK539784 https://www.ncbi.nlm.nih.gov/books/NBK539784/',
    'SP_HAND': 'StatPearls, Hand Compartments, NBK532942 https://www.ncbi.nlm.nih.gov/books/NBK532942/',
    'SP_AAW': 'StatPearls, Anterolateral Abdominal Wall, NBK525975 https://www.ncbi.nlm.nih.gov/books/NBK525975/',
}

# region -> list of (textbook muscle, vocabulary id or None, bones it needs)
REGIONS = {
  'back_extrinsic_superficial': dict(src=['SP_EXTR', 'SP_BACK'], items=[
      ('trapezius', 'trapezius', ['occiput', 'C7-T12 spines', 'clavicle', 'scapula']),
      ('latissimus dorsi', 'latissimus_dorsi', ['T7-L5 spines', 'thoracolumbar fascia', 'iliac crest', 'humerus']),
      ('levator scapulae', 'levator_scapulae', ['C1-C4 transverse', 'scapula']),
      ('rhomboid major and minor', 'rhomboids', ['C7-T5 spines', 'scapula medial border'])]),
  'back_extrinsic_intermediate': dict(src=['SP_EXTR', 'SP_THX'], items=[
      ('serratus posterior superior', 'serratus_posterior_superior', ['spines', 'ribs']),
      ('serratus posterior inferior', 'serratus_posterior_inferior', ['spines', 'ribs'])]),
  'back_intrinsic': dict(src=['SP_BACKM', 'SP_BACK'], items=[
      ('erector spinae: iliocostalis, longissimus, spinalis (common tendinous origin)', 'erector_spinae', ['sacrum', 'iliac crest', 'vertebrae', 'ribs', 'occiput']),
      ('semispinalis', 'semispinalis', ['transverse and spinous processes', 'occiput']),
      ('multifidus', 'multifidus', ['sacrum', 'vertebrae']),
      ('rotatores', 'rotatores', ['vertebrae']),
      ('splenius capitis / cervicis', ['splenius_capitis', 'splenius_cervicis'], ['nuchal ligament', 'spines', 'occiput / C1-C3']),
      ('quadratus lumborum', 'quadratus_lumborum', ['iliac crest', 'rib 12', 'L1-L4 transverse']),
      ('interspinales / intertransversarii', None, ['vertebrae']),
      ('levatores costarum', None, ['transverse processes', 'ribs'])]),
  'thoracic_wall': dict(src=['SP_THX', 'SP_DIA'], items=[
      ('external / internal / innermost intercostals', 'intercostals', ['ribs 1-12']),
      ('subcostales', None, ['lower ribs']),
      ('transversus thoracis', None, ['sternum', 'costal cartilages']),
      ('diaphragm', None, ['xiphoid', 'costal margin', 'lumbar vertebrae (crura)'])]),
  'anterior_thorax_girdle': dict(src=['SP_THX', 'SP_ULM'], items=[
      ('pectoralis major (clavicular, sternocostal, abdominal parts)', 'pectoralis_major', ['clavicle', 'sternum', 'ribs', 'humerus']),
      ('pectoralis minor', 'pectoralis_minor', ['ribs 3-5', 'coracoid']),
      ('subclavius', 'subclavius', ['rib 1', 'clavicle']),
      ('serratus anterior', 'serratus_anterior', ['ribs 1-8/9', 'scapula medial border'])]),
  'abdominal_wall': dict(src=['SP_AAW'], items=[
      ('rectus abdominis', 'rectus_abdominis', ['pubis', 'costal cartilages 5-7', 'xiphoid']),
      ('external oblique', 'external_oblique', ['lower ribs', 'iliac crest', 'pubis']),
      ('internal oblique', 'internal_oblique', ['thoracolumbar fascia', 'iliac crest', 'inguinal ligament', 'lower ribs']),
      ('transversus abdominis', 'transversus_abdominis', ['costal cartilages', 'thoracolumbar fascia', 'iliac crest', 'pubis']),
      ('pyramidalis (inconstant)', None, ['pubis']), ('cremaster', None, ['inguinal ligament'])]),
  'neck': dict(src=['SP_THX', 'SP_BACK'], items=[
      ('sternocleidomastoid', 'sternocleidomastoid', ['sternum', 'clavicle', 'mastoid']),
      ('scalenes (anterior, middle, posterior)', 'scalenes', ['cervical transverse', 'ribs 1-2']),
      ('longus colli / capitis', ['longus_colli', 'longus_capitis'], ['cervical bodies', 'occiput']),
      ('suboccipital group', None, ['C1', 'C2', 'occiput']),
      ('infrahyoid / suprahyoid', None, ['hyoid', 'sternum', 'mandible'])]),
  'scapulohumeral': dict(src=['SP_ULM', 'SP_RC', 'SP_DELT'], items=[
      ('deltoid (clavicular, acromial, spinal parts)', 'deltoid', ['clavicle', 'acromion', 'scapular spine', 'humerus']),
      ('supraspinatus', 'supraspinatus', ['scapula', 'humerus greater tubercle']),
      ('infraspinatus', 'infraspinatus', ['scapula', 'humerus greater tubercle']),
      ('teres minor', 'teres_minor', ['scapula', 'humerus greater tubercle']),
      ('subscapularis', 'subscapularis', ['scapula', 'humerus lesser tubercle']),
      ('teres major', 'teres_major', ['scapula inferior angle', 'humerus'])]),
  'arm': dict(src=['SP_ULM'], items=[
      ('biceps brachii (long, short head)', 'biceps_brachii', ['scapula', 'radius']),
      ('brachialis', 'brachialis', ['humerus', 'ulna']),
      ('coracobrachialis', 'coracobrachialis', ['coracoid', 'humerus']),
      ('triceps brachii (long, lateral, medial head)', 'triceps_brachii', ['scapula', 'humerus', 'ulna']),
      ('anconeus', 'anconeus', ['humerus', 'ulna'])]),
  'forearm': dict(src=['SP_FAM', 'SP_FAC'], note='twenty muscles in anterior (flexor) and posterior (extensor) compartments; vocabulary lists 19 incl. brachioradialis', items=[
      ('anterior superficial: pronator teres, FCR, palmaris longus, FCU', ['pronator_teres', 'flexor_carpi_radialis', 'palmaris_longus', 'flexor_carpi_ulnaris'], ['humerus medial epicondyle', 'radius', 'ulna', 'carpals/metacarpals']),
      ('anterior intermediate/deep: FDS, FDP, FPL, pronator quadratus', ['flexor_digitorum_superficialis', 'flexor_digitorum_profundus', 'flexor_pollicis_longus', 'pronator_quadratus'], ['radius', 'ulna', 'phalanges']),
      ('posterior superficial: brachioradialis, ECRL, ECRB, ED, EDM, ECU', ['brachioradialis', 'extensor_carpi_radialis_longus', 'extensor_carpi_radialis_brevis', 'extensor_digitorum', 'extensor_digiti_minimi', 'extensor_carpi_ulnaris'], ['humerus lateral epicondyle', 'metacarpals', 'phalanges']),
      ('posterior deep: supinator, APL, EPB, EPL, extensor indicis', ['supinator', 'abductor_pollicis_longus', 'extensor_pollicis_brevis', 'extensor_pollicis_longus', 'extensor_indicis'], ['radius', 'ulna', 'thumb/index'])]),
  'hand': dict(src=['SP_HAND'], items=[
      ('thenar group', 'thenar_muscles', ['carpals', 'thumb']),
      ('hypothenar group', 'hypothenar_muscles', ['carpals', 'fifth finger']),
      ('adductor pollicis', None, ['metacarpals 2-3', 'thumb']),
      ('lumbricals (4)', None, ['FDP tendons', 'extensor expansions']),
      ('dorsal and palmar interossei', 'hand_interossei', ['metacarpals', 'phalanges'])]),
}

# Bone/motion sources already in the journal (ENGINE-01 A, Nord): kinematics only, no soft tissue
BONE_SOURCES = ['nord/engine-01-a-thorax-source 6f30af4 (T12 + 36 chest instances)', 'nord/engine-01-a-shoulder-source a0a404f',
                'nord/engine-01-a-forearm-hand-source 0449203', 'nord/engine-01-a-cervical-source b181c26',
                'nord/engine-01-a-upper-integration 31e2c79 (115 upper roles)']

# Nord #8147489828: diagnostic par A bone poses come from the shared bank, not a second transform set
BONE_BINDING = dict(
    bank='experiments/engine-01-a-upper-integration/profile.mjs @31e2c79 (prepare -> entries[j].id, frames[i].matrices[j]; seek: pair.seek(t), pair.right[slot].matrixWorld)',
    slots=dict(left=dict(clavicle=129, scapula=130, humerus=42), right=dict(clavicle=131, scapula=132, humerus=72)),
    bank_columns=dict(left=[84, 85, 0], right=[86, 87, 30]),
    parents='clavicle/scapula follow lp2-l1, humerus lp2-shoulder-ramp (computational parents, not anatomical hierarchy)',
    rules=['own C05 placement per side: do not re-mirror left world poses', '+X forward, +Y up, +Z right; metres, degrees, seconds, column-major matrices'],
    open=['not proven compatible with the current C build, donor registration or MUSCLE-06 attachments', 'one confirmed bind needed before modelling the shared joint',
          'tissue source to be approved by Lead and Anatomy; NIH 3D arm entries 12629/12628 are reference candidates only, terms unconfirmed, do not copy meshes'])

# Build order: first what the trainer's current exercises load and what shapes the visible silhouette
BUILD_ORDER = [   # v1.2: Trainer #8148193616 adjustment for upcoming heel raises / push-ups (exercise priority, not geometry or binding)
  '1 lumbar stabilizers: erector_spinae, multifidus, quadratus_lumborum, thoracolumbar fascia',
  '2 shoulder-girdle silhouette: trapezius, latissimus_dorsi, deltoid, pectoralis_major',
  '3 scapular stabilizers: serratus_anterior, trapezius, rhomboids (levator_scapulae, pectoralis_minor with them)',
  '4 linked functional group: rotator cuff (+teres_major), triceps_brachii, pectoralis_major',
  '5 contact chain before any push-up acceptance: elbow (biceps, brachialis, anconeus), forearm compartments, wrist, hand',
  '6 later unless needed for movement or owner scope: neck, thoracic wall, diaphragm',
]

def vocab():
    raw = subprocess.run(['git', 'show', 'origin/main:anatomy-rigged/assets/muscles.json'], capture_output=True, check=True).stdout
    return raw, json.loads(raw)

def build():
    raw, v = vocab()
    upper_groups = {'neck', 'shoulders', 'chest', 'upper_back', 'lower_back', 'abs', 'arms_front', 'arms_back', 'forearms', 'hands'}
    vocab_upper = sorted(m['id'] for m in v['muscles'] if m['group'] in upper_groups)
    used = {j for r in REGIONS.values() for _, i, _ in r['items'] if i for j in (i if isinstance(i, list) else [i])}
    missing_vocab_id = [(reg, name) for reg, r in REGIONS.items() for name, i, _ in r['items'] if i is None]
    return dict(
        registry='MUSCLE-06', version='2.5', scope='above pelvis: trunk, thorax, neck, shoulder girdle, upper limbs (right side described; left = mirror)',
        rules='textbook only; no donor geometry, coordinates, attachment areas from data or physiological parameters',
        vocabulary=dict(path='anatomy-rigged/assets/muscles.json@origin/main', sha256=hashlib.sha256(raw).hexdigest(), upper_ids=len(vocab_upper)),
        sources=SOURCES, regions=REGIONS, bone_sources=BONE_SOURCES, bone_binding=BONE_BINDING,
        group1_spine_specs=dict(multifidus=spine_param.multifidus_specs(), erector_spinae=spine_param.erector_specs(), tlf=spine_param.tlf_specs(),
                                required_keys_R=[list(k) for k in spine_param.required_keys('R')], status='synthetic-tested generator, display paths, attachments not_confirmed'),
        group2_3_fans=dict(specs=fan_param.fan_specs(), required_keys_R=[list(k) for k in fan_param.required_keys('R')],
                           layering_needed=['trapezius over rhomboids', 'latissimus over serratus anterior (inferior part)', 'pectoralis major over pectoralis minor'],
                           rotator_cuff=dict(specs=wrap_param.ROTATOR_CUFF, status='experimental wrapped fans sharing the head sphere; wrap sides superior/posterior/anterior from masks'),
                           deltoid=dict(spec=wrap_param.DELTOID, status='experimental wrapped fan over a humeral-head sphere; sphere and lateral axis must come from masks'),
                           not_built=['pectoralis major bilaminar twisted insertion: a single fan cannot represent the fold, needs two laminae']),
        group5_arm=dict(bands=arm_param.BANDS, elbow_wrapped=arm_param.ELBOW_WRAPPED, required_keys_R=[list(k) for k in arm_param.required_keys('R')],
                        needs=['elbow cylinder (centre, axis, radius, anterior/posterior directions) in the humerus frame from masks'],
                        status='experimental; synthetic 90 deg elbow flexion; tuberosity/olecranon points need Anatomy (Lead #8154189636)'),
        group5b_forearm=dict(bands=forearm_param.BANDS, radius_wrapped=forearm_param.RADIUS_WRAPPED, required_keys_R=[list(k) for k in forearm_param.required_keys('R')],
                             needs=['radius cylinder (centre, axis, radius, anterior/posterior-lateral directions) in the radius frame', 'carpal/metacarpal/phalanx slots for wrist and finger muscles'],
                             status='experimental; synthetic 70 deg pronation + C-like fixed radius; C does not exercise pronation (Lead #8154652940)'),
        group5c_wrist_digits=dict(specs=hand_param.specs(), required_keys_R=[list(k) for k in hand_param.required_keys('R')],
                                  shared_prefixes=hand_param.shared_prefixes(),
                                  status='experimental; synthetic 40 deg wrist flexion; C moves the hand as one block (Lead #8185738930); intrinsics not built'),
        group5d_hand_intrinsic=dict(specs=hand_param.intrinsic_specs(), skipped=hand_param.INTRINSIC_SKIPPED,
                                  required_keys_R=[list(k) for k in hand_param.intrinsic_required_keys('R')],
                                  status='experimental; synthetic 30 deg MCP flexion; C keeps fingers fixed (Lead #8185738930)'),
        group6_neck=dict(specs=neck_param.FANS, required_keys_R=[list(k) for k in neck_param.required_keys('R')],
                         status='experimental; synthetic 35 deg neck flexion; mastoid/nuchal zones on skull 134, jaw forbidden'),
        group2_3=dict(landmarks=group2_candidates.LANDMARKS, slots=group2_candidates.slot_status(), status='textbook candidates; C1-C7 120-126, sternum 159, occiput = zone on skull 134, jaw 133 forbidden (Lead #8153592363)'),
        group1=dict(slots=slots_group1.SLOTS, slot_notes=slots_group1.SLOT_NOTES, landmarks=slots_group1.LANDMARKS, status=slots_group1.STATUS,
                    pose_contract='Lead #8149939879: D=deep(pair), pair.seek(0), D.update(), Mj=D.objects[j].matrixWorld; start of C, not anatomical neutral; verified Nord #8150270843 #8150552376'), build_order=BUILD_ORDER,
        vocabulary_gaps=dict(textbook_without_vocab_id=missing_vocab_id,
                             vocab_upper_not_referenced=[i for i in vocab_upper if i not in used]),
        status=dict(model='no upper-body soft tissue in CT line (ENGINE-01 A sources are bones/kinematics)', all_regions='not_reported'))

if __name__ == '__main__':
    out = build()
    json.dump(out, open('structures.upper.json', 'w'), ensure_ascii=False, indent=1, default=list)
    g = out['vocabulary_gaps']
    print('regions', len(REGIONS), 'items', sum(len(r['items']) for r in REGIONS.values()), 'vocab upper', out['vocabulary']['upper_ids'])
    print('no vocab id', len(g['textbook_without_vocab_id']), [n for _, n in g['textbook_without_vocab_id']])
    print('vocab not referenced', g['vocab_upper_not_referenced'])

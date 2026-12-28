"""MUSCLE-05 (#3, owner #7881836379, Claude #7882129667, Anatomy #7882403374): machine-readable registry of the first-queue
right thigh / pelvis structures for the display layer. TEXTBOOK STRUCTURE ONLY: no coordinates, no donor attachments, no forces.
Every attachment is a named textbook landmark with donor status UNKNOWN until Anatomy labels it on the actual meshes.
`python3 build_registry.py` writes structures.right.json; `python3 -m unittest test_registry` checks it."""
import json, os

SOURCES = {
    'SP_QUAD': 'StatPearls, Thigh Quadriceps Muscle, NBK513334 https://www.ncbi.nlm.nih.gov/books/NBK513334/',
    'SP_ANT': 'StatPearls, Anterior Thigh Muscles, NBK538425 https://www.ncbi.nlm.nih.gov/books/NBK538425/',
    'SP_RF': 'StatPearls, Rectus Femoris Muscle https://www.statpearls.com/point-of-care/28274',
    'SP_HAM': 'StatPearls, Hamstring Muscle, NBK546688 https://www.ncbi.nlm.nih.gov/books/NBK546688/',
    'SP_POST': 'StatPearls, Posterior Thigh Muscles https://www.statpearls.com/point-of-care/32252',
    'SP_ADM': 'StatPearls, Thigh Adductor Magnus Muscle, NBK534842 https://www.ncbi.nlm.nih.gov/books/NBK534842/',
    'SP_GMED': 'StatPearls, Gluteus Medius, NBK557509 https://www.ncbi.nlm.nih.gov/books/NBK557509/',
    'SP_GMAX': 'StatPearls, Gluteus Maximus Muscle, NBK538193 https://www.ncbi.nlm.nih.gov/books/NBK538193/',
    'SP_GMIN': 'StatPearls, Gluteus Minimus Muscle https://www.statpearls.com/point-of-care/22327',
    'EL_BFSH': 'Elsevier Complete Anatomy, Short Head of Biceps Femoris https://www.elsevier.com/resources/anatomy/muscular-system/muscles-of-lower-limb/short-head-of-biceps-femoris/20384',
    'EL_ADM': 'Elsevier Complete Anatomy, Adductor Magnus https://www.elsevier.com/resources/anatomy/muscular-system/muscles-of-lower-limb/adductor-magnus/24411',
    'EL_GMIN': 'Elsevier Complete Anatomy, Gluteus Minimus https://www.elsevier.com/resources/anatomy/muscular-system/muscles-of-lower-limb/gluteus-minimus-muscle/23974',
    'RP_GLUT': 'Radiopaedia, Gluteal muscles https://www.radiopaedia.org/articles/gluteal-muscles',
    'SP_ILIO': 'StatPearls, Iliopsoas Muscle, NBK531508 https://www.ncbi.nlm.nih.gov/books/NBK531508/',
    'SP_FEMTRI': 'StatPearls, Femoral Triangle, NBK541140 https://www.ncbi.nlm.nih.gov/books/NBK541140/',
    'SP_MED': 'StatPearls, Medial Thigh Muscles, NBK534775 https://www.ncbi.nlm.nih.gov/books/NBK534775/',
    'SP_TFL': 'StatPearls, Tensor Fasciae Latae Muscle, NBK499870 https://www.ncbi.nlm.nih.gov/books/NBK499870/',
    'SP_SART': 'StatPearls, Thigh Sartorius Muscle, NBK532889 https://www.ncbi.nlm.nih.gov/books/NBK532889/',
    'RYAN14': 'Ryan JM et al. Origin of the direct and reflected head of the rectus femoris: an anatomic study. Arthroscopy 2014 (12 hips) https://read.qxmd.com/read/24793210',
    'ATZ_IHRF': 'Atzmon R et al. The anatomical properties of the indirect head of the rectus femoris tendon: a cadaveric study (26 hips) https://cris.bgu.ac.il/en/publications/the-anatomical-properties-of-the-indirect-head-of-the-rectus-femo-2/',
    'HASS95': 'Hasselman CT et al. An explanation for various rectus femoris strain injuries using previously undescribed muscle architecture. Am J Sports Med 1995;23:493-9, PMID 7573663 https://pubmed.ncbi.nlm.nih.gov/7573663/',
    'PTC24': 'Surg Radiol Anat 2024, proximal tendinous complex of rectus femoris, 48 hemipelvis https://link.springer.com/article/10.1007/s00276-024-03411-z',
    'SP_LEGPOST': 'StatPearls, Leg Posterior Compartment, NBK537340 https://www.ncbi.nlm.nih.gov/books/NBK537340/',
    'SP_PTA': 'StatPearls, Posterior Tibial Artery, NBK536981 https://www.ncbi.nlm.nih.gov/books/NBK536981/',
    'SP_TIBN': 'StatPearls, Tibial Nerve, NBK537028 https://www.ncbi.nlm.nih.gov/books/NBK537028/',
    'SP_CALF': 'StatPearls, Calf https://www.statpearls.com/point-of-care/24167',
    'EL_GFAS': 'Elsevier Complete Anatomy, Gluteal Fascia https://www.elsevier.com/resources/anatomy/connective-tissue/fasciae/gluteal-fascia-right/17710',
    'SP_PIRI': 'StatPearls, Piriformis Muscle, NBK519497 https://www.ncbi.nlm.nih.gov/books/NBK519497/',
    'SP_GEM': 'StatPearls, Gemelli Muscles, NBK557420 https://www.ncbi.nlm.nih.gov/books/NBK557420/',
    'SP_FOOTM': 'StatPearls, Foot Muscles, NBK539705 https://www.ncbi.nlm.nih.gov/books/NBK539705/',
    'SP_FOOTV': 'StatPearls, Foot Veins (plantar layers), NBK542295 https://www.ncbi.nlm.nih.gov/books/NBK542295/',
    'SP_SPS': 'StatPearls, Superficial Perineal Space, NBK542289 https://www.ncbi.nlm.nih.gov/books/NBK542289/',
    'SP_PBODY': 'StatPearls, Perineal Body, NBK537345 https://www.ncbi.nlm.nih.gov/books/NBK537345/',
    'SP_PFD': 'StatPearls, Pelvic Floor Dysfunction, NBK559246 https://www.ncbi.nlm.nih.gov/books/NBK559246/',
    'SP_SCROT': 'StatPearls, Scrotum, NBK549893 https://www.ncbi.nlm.nih.gov/books/NBK549893/',
    'SP_INGL': 'StatPearls, Inguinal Ligament, NBK542321 https://www.ncbi.nlm.nih.gov/books/NBK542321/',
    'SP_AAW': 'StatPearls, Anterolateral Abdominal Wall, NBK525975 https://www.ncbi.nlm.nih.gov/books/NBK525975/',
    'TAK14': 'Takizawa M et al. Why adductor magnus muscle is large. Scand J Med Sci Sports 2014;24:197-203, PMID 22537037 https://pubmed.ncbi.nlm.nih.gov/22537037/',
}

# Rig segments (rigid bodies of the player) and the bones/soft structures they carry. Tibia and fibula move as ONE segment in the
# current rig (Anatomy #7881683091: identical transforms within 2e-10 mm). Sacrum: separate mesh (slot 107, QA #7884108594), rigid
# with the pelvis on the exact replay but with its own local frame (Anatomy #7884772191); coccyx/fascia/ligament: no separate label.
SEGMENTS = {
    'pelvis': ['ilium', 'ischium', 'pubis', 'sacrum', 'coccyx', 'thoracolumbar_fascia', 'sacrotuberous_ligament'],
    'femur': ['femur'],
    'patella': ['patella'],
    'leg': ['tibia', 'fibula'],
    'lumbar_spine': ['lumbar_vertebrae'],   # v1.4: only for the psoas origin; rig segment/joint to be confirmed (Nord/Lead)
}
JOINTS = {'hip': ('pelvis', 'femur'), 'knee': ('femur', 'leg'), 'patellofemoral': ('femur', 'patella'), 'lumbosacral': ('lumbar_spine', 'pelvis')}
# Non-joint soft links that carry a route between segments (not bone contacts).
LINKS = {'patellar_ligament': ('patella', 'leg'), 'iliotibial_tract': ('femur', 'leg')}

U = 'UNKNOWN'


def S(id, ru, en, group, muscle, route, joints, proximal, distal, innervation, src, **kw):
    """route: ordered list of [segment, bone_or_landmark_owner, textbook_landmark]; joints: textbook joints crossed."""
    d = dict(id=id, side='right', name_ru=ru, name_en=en, group=group, muscle=muscle,
             route=[dict(segment=s, structure=b, landmark=l) for s, b, l in route],
             joints_crossed=joints, proximal_textbook=proximal, distal_textbook=distal, innervation_textbook=innervation,
             sources=src,
             status=dict(shape_source=U, proximal_attachment_donor=U, distal_attachment_donor=U, path_donor=U,
                         force_calculation='not_available', activation_display='forbidden_from_length'),
             anatomy_candidates=[], shared_tendon_with=[], notes=[])
    d.update(kw); return d


STRUCTURES = [
    S('rf_direct', 'Прямая мышца бедра, прямая головка', 'Rectus femoris, direct (straight) head', 'quadriceps', 'rectus_femoris',
      [('pelvis', 'ilium', 'anterior inferior iliac spine'), ('patella', 'patella', 'base of patella via quadriceps tendon'),
       ('leg', 'tibia', 'tibial tuberosity via patellar ligament')], ['hip', 'knee'],
      'anterior inferior iliac spine', 'quadriceps tendon -> patella -> patellar ligament -> tibial tuberosity', 'femoral nerve',
      ['SP_RF', 'SP_ANT', 'SP_QUAD'], shared_tendon_with=['rf_reflected', 'vl', 'vm', 'vi'],
      notes=['v1.5: direct-head footprint on AIIS ~10.6x19.6 mm (ATZ_IHRF) to 13.4x26.0 mm (RYAN14); superficial anterior proximal tendon (HASS95)'], sources_v15=['RYAN14', 'ATZ_IHRF', 'HASS95'],
      anatomy_candidates=[dict(ref='#7882403374', zone='patella central cap', status=U, note='RF/VI candidate, laminae not separable from bone')]),
    S('rf_reflected', 'Прямая мышца бедра, отражённая головка', 'Rectus femoris, reflected (indirect) head', 'quadriceps', 'rectus_femoris',
      [('pelvis', 'ilium', 'superior acetabular ridge'), ('patella', 'patella', 'base of patella via quadriceps tendon'),
       ('leg', 'tibia', 'tibial tuberosity via patellar ligament')], ['hip', 'knee'],
      'superior acetabular ridge', 'conjoined with direct head -> quadriceps tendon', 'femoral nerve', ['SP_RF', 'SP_ANT'],
      shared_tendon_with=['rf_direct'], notes=['single-head variant reported (SP_RF); display both heads only as conditional volumes',
             'v1.5 (Lead #8131859217): footprint on lateral ilium / superior acetabulum and capsule, length ~38-48 mm in cadaver series (ATZ_IHRF 38.1 mm; RYAN14 47.7 mm); firmly attached, then a free tendon over the acetabulum (ATZ_IHRF)',
             'architecture: indirect head continues as the DEEP intramuscular (central) tendon, bipennate; direct head as the SUPERFICIAL anterior tendon, unipennate proximal belly (HASS95); both converge into a common tendon (PTC24)',
             'variants: inferior/superior aponeurotic expansions ~44-48%; muscle fibres arising already on the free part of the indirect tendon 39.6% (PTC24); a third tendon may exist',
             'model consequence: under the superficial TFL-sartorius interval the expected deep tissue is RF (direct superficial, reflected deeper and lateral along the acetabular rim) over the capsule/gmin; a single RF profile from AIIS omits the deep central tendon - do NOT close the superficial interval to contact'],
      sources_v15=['RYAN14', 'ATZ_IHRF', 'HASS95', 'PTC24']),
    S('vl', 'Латеральная широкая мышца', 'Vastus lateralis', 'quadriceps', 'vastus_lateralis',
      [('femur', 'femur', 'proximal lateral femur / lateral lip of linea aspera'), ('patella', 'patella', 'lateral patella via quadriceps tendon'),
       ('leg', 'tibia', 'tibial tuberosity via patellar ligament')], ['knee'],
      'proximal lateral femur, lateral lip of linea aspera', 'lateral patella -> patellar ligament -> tibia', 'femoral nerve',
      ['SP_QUAD', 'SP_ANT'], shared_tendon_with=['rf_direct', 'vm', 'vi'],
      anatomy_candidates=[dict(ref='#7882403374', zone='patella lateral cap', status=U, note='VL candidate only')]),
    S('vm', 'Медиальная широкая мышца', 'Vastus medialis', 'quadriceps', 'vastus_medialis',
      [('femur', 'femur', 'inferior intertrochanteric line / medial lip of linea aspera'), ('patella', 'patella', 'medial base and border of patella'),
       ('leg', 'tibia', 'tibial tuberosity via patellar ligament')], ['knee'],
      'inferior intertrochanteric line, medial lip of linea aspera', 'medial base/border of patella -> patellar ligament -> tibia',
      'femoral nerve', ['SP_ANT', 'SP_QUAD'], shared_tendon_with=['rf_direct', 'vl', 'vi'],
      anatomy_candidates=[dict(ref='#7882403374', zone='patella medial cap', status=U, note='VM candidate only')]),
    S('vi', 'Промежуточная широкая мышца', 'Vastus intermedius', 'quadriceps', 'vastus_intermedius',
      [('femur', 'femur', 'anterior and lateral femoral shaft'), ('patella', 'patella', 'deep layer of quadriceps tendon'),
       ('leg', 'tibia', 'tibial tuberosity via patellar ligament')], ['knee'],
      'anterior and lateral surfaces of femoral shaft', 'deep quadriceps tendon -> patella -> patellar ligament -> tibia', 'femoral nerve',
      ['SP_ANT', 'SP_QUAD'], shared_tendon_with=['rf_direct', 'vl', 'vm'],
      anatomy_candidates=[dict(ref='#7882403374', zone='patella central cap', status=U, note='RF/VI candidate')]),
    S('bf_long', 'Двуглавая мышца бедра, длинная головка', 'Biceps femoris, long head', 'hamstrings', 'biceps_femoris',
      [('pelvis', 'ischium', 'ischial tuberosity (conjoint tendon with semitendinosus)'), ('leg', 'fibula', 'fibular head'),
       ('leg', 'tibia', 'lateral tibial condyle')], ['hip', 'knee'],
      'ischial tuberosity, conjoint tendon with semitendinosus', 'fibular head, lateral tibial condyle', 'tibial division of sciatic nerve',
      ['SP_HAM', 'SP_POST'], shared_tendon_with=['bf_short', 'st']),
    S('bf_short', 'Двуглавая мышца бедра, короткая головка', 'Biceps femoris, short head', 'hamstrings', 'biceps_femoris',
      [('femur', 'femur', 'lateral lip of linea aspera / lateral supracondylar line'), ('leg', 'fibula', 'fibular head (common tendon)')], ['knee'],
      'lateral lip of linea aspera, lateral supracondylar line', 'common biceps tendon -> fibular head', 'common fibular division of sciatic nerve',
      ['SP_HAM', 'EL_BFSH'], shared_tendon_with=['bf_long'], notes=['may be absent as a normal variant (StatPearls)']),
    S('st', 'Полусухожильная мышца', 'Semitendinosus', 'hamstrings', 'semitendinosus',
      [('pelvis', 'ischium', 'ischial tuberosity (conjoint tendon with BF long head)'), ('leg', 'tibia', 'medial tibial surface (pes anserinus)')],
      ['hip', 'knee'], 'ischial tuberosity', 'medial proximal tibia, pes anserinus', 'tibial division of sciatic nerve',
      ['SP_HAM', 'SP_POST'], shared_tendon_with=['bf_long']),
    S('sm', 'Полуперепончатая мышца', 'Semimembranosus', 'hamstrings', 'semimembranosus',
      [('pelvis', 'ischium', 'ischial tuberosity'), ('leg', 'tibia', 'posteromedial tibial condyle')], ['hip', 'knee'],
      'ischial tuberosity', 'posteromedial tibial condyle', 'tibial division of sciatic nerve', ['SP_HAM', 'SP_POST']),
    S('gmax', 'Большая ягодичная мышца', 'Gluteus maximus', 'gluteals', 'gluteus_maximus',
      [('pelvis', 'ilium', 'posterior ilium; sacrum; thoracolumbar fascia; sacrotuberous ligament'),
       ('femur', 'femur', 'gluteal tuberosity')], ['hip'],
      'ilium, sacrum, thoracolumbar fascia, sacrotuberous ligament', 'gluteal tuberosity of femur and iliotibial tract',
      'inferior gluteal nerve', ['SP_GMAX', 'RP_GLUT'],
      branches=[dict(id='gmax_itt', distal_textbook='iliotibial tract', via_link='iliotibial_tract', status=U,
                     note='continuation to the leg via ITT: textbook-contested whether it crosses the knee; not displayed as a knee crosser')],
      notes=['proximal fan spans several structures: one volume, attachment sub-zones UNKNOWN']),
    S('gmed', 'Средняя ягодичная мышца', 'Gluteus medius', 'gluteals', 'gluteus_medius',
      [('pelvis', 'ilium', 'gluteal surface of ilium'), ('femur', 'femur', 'superoposterior and lateral facets of greater trochanter')],
      ['hip'], 'gluteal surface of ilium', 'superoposterior and lateral facets of greater trochanter', 'superior gluteal nerve',
      ['SP_GMED', 'RP_GLUT']),
    S('gmin', 'Малая ягодичная мышца', 'Gluteus minimus', 'gluteals', 'gluteus_minimus',
      [('pelvis', 'ilium', 'ilium between anterior and inferior gluteal lines'), ('femur', 'femur', 'anterior facet of greater trochanter')],
      ['hip'], 'ilium between anterior and inferior gluteal lines', 'anterior facet of greater trochanter', 'superior gluteal nerve',
      ['SP_GMIN', 'EL_GMIN', 'RP_GLUT']),
    S('am_adductor', 'Большая приводящая, приводящая часть', 'Adductor magnus, adductor (pubofemoral) part', 'adductors', 'adductor_magnus',
      [('pelvis', 'pubis', 'inferior pubic ramus / ischial ramus'), ('femur', 'femur', 'gluteal tuberosity, linea aspera, medial supracondylar line')],
      ['hip'], 'inferior pubic ramus, ischial ramus', 'gluteal tuberosity, linea aspera, medial supracondylar line', 'obturator nerve',
      ['SP_ADM', 'EL_ADM'], notes=['adductor minimus may be a partly separate upper division (variant)']),
    S('am_ischiocondylar', 'Большая приводящая, седалищно-мыщелковая часть', 'Adductor magnus, ischiocondylar (hamstring) part',
      'adductors', 'adductor_magnus',
      [('pelvis', 'ischium', 'inferolateral ischial tuberosity'), ('femur', 'femur', 'adductor tubercle of medial femoral condyle')], ['hip'],
      'ischial tuberosity', 'adductor tubercle, medial supracondylar line', 'tibial division of sciatic nerve', ['SP_ADM', 'EL_ADM'],
      notes=['does NOT cross the knee although it ends at the femoral condyle']),
    # v1.4 (Lead #8130799860, #8129763673): anterior hip / medial thigh neighbours, textbook only, no coordinates
    S('psoas_major', 'Большая поясничная мышца', 'Psoas major', 'iliopsoas', 'psoas_major',
      [('lumbar_spine', 'lumbar_vertebrae', 'lumbar vertebrae (T12-L5 per source)'), ('femur', 'femur', 'lesser trochanter (common iliopsoas tendon)')],
      ['lumbosacral', 'hip'], 'lumbar vertebrae', 'lesser trochanter', 'lumbar plexus L1-L3', ['SP_ILIO', 'SP_ANT'], shared_tendon_with=['iliacus'],
      notes=['passes deep to the inguinal ligament anterior to the hip joint; lateral floor of the femoral triangle (SP_FEMTRI)',
             'requires a lumbar segment not yet in this registry rig: route beyond the pelvis is conditional']),
    S('iliacus', 'Подвздошная мышца', 'Iliacus', 'iliopsoas', 'iliacus',
      [('pelvis', 'ilium', 'iliac fossa'), ('femur', 'femur', 'lesser trochanter (common iliopsoas tendon)')], ['hip'],
      'iliac fossa', 'lesser trochanter', 'femoral nerve', ['SP_ILIO', 'SP_ANT'], shared_tendon_with=['psoas_major'],
      notes=['with psoas major forms the lateral floor of the femoral triangle, anterior to the hip capsule']),
    S('sartorius', 'Портняжная мышца', 'Sartorius', 'anterior_thigh', 'sartorius',
      [('pelvis', 'ilium', 'anterior superior iliac spine'), ('leg', 'tibia', 'superomedial tibia (pes anserinus)')], ['hip', 'knee'],
      'anterior superior iliac spine', 'superomedial tibia via pes anserinus', 'femoral nerve', ['SP_SART', 'SP_ANT'],
      notes=['most superficial anterior-compartment muscle; lateral border of the femoral triangle']),
    S('tfl', 'Напрягатель широкой фасции', 'Tensor fasciae latae', 'gluteals', 'tensor_fasciae_latae',
      [('pelvis', 'ilium', 'anterior superior iliac spine and anterior iliac crest'), ('leg', 'tibia', 'Gerdy tubercle via iliotibial tract')],
      ['hip', 'knee'], 'ASIS, anterior iliac crest', 'iliotibial tract -> Gerdy tubercle', 'superior gluteal nerve', ['SP_TFL'],
      notes=['belly usually ends before the greater trochanter; lies between layers of the iliotibial tract (SP_TFL)',
             'iliotibial tract has no separate label (LINK_CONSTRAINTS): distal part conditional']),
    S('pectineus', 'Гребенчатая мышца', 'Pectineus', 'adductors', 'pectineus',
      [('pelvis', 'pubis', 'pectineal line of the superior pubic ramus'), ('femur', 'femur', 'pectineal line, lesser trochanter to linea aspera')],
      ['hip'], 'pectineal line of pubis', 'pectineal line of femur', 'femoral nerve (variably obturator)', ['SP_MED', 'SP_FEMTRI'],
      notes=['medial floor of the femoral triangle, medial to iliopsoas']),
    S('adductor_longus', 'Длинная приводящая мышца', 'Adductor longus', 'adductors', 'adductor_longus',
      [('pelvis', 'pubis', 'body of pubis'), ('femur', 'femur', 'middle third of linea aspera')], ['hip'],
      'body of pubis', 'middle third of linea aspera', 'obturator nerve', ['SP_MED', 'SP_FEMTRI'],
      notes=['medial border of the femoral triangle']),
    S('adductor_brevis', 'Короткая приводящая мышца', 'Adductor brevis', 'adductors', 'adductor_brevis',
      [('pelvis', 'pubis', 'body and inferior ramus of pubis'), ('femur', 'femur', 'pectineal line / proximal linea aspera')], ['hip'],
      'body and inferior ramus of pubis', 'pectineal line and proximal linea aspera', 'obturator nerve', ['SP_MED']),
    S('gracilis', 'Тонкая мышца', 'Gracilis', 'adductors', 'gracilis',
      [('pelvis', 'pubis', 'body and inferior ramus of pubis'), ('leg', 'tibia', 'medial proximal tibia (pes anserinus)')], ['hip', 'knee'],
      'anterior body and inferior ramus of pubis', 'medial proximal tibia via pes anserinus', 'obturator nerve', ['SP_MED']),
]

NEIGHBOURHOODS_V16 = [
    dict(id='tarsal_tunnel', sources=['SP_TIBN', 'SP_LEGPOST'],
         order_anterior_to_posterior=['tibialis posterior tendon', 'flexor digitorum longus tendon', 'posterior tibial artery and veins',
                                      'tibial nerve', 'flexor hallucis longus tendon'],
         rule='behind the medial malleolus a window between the FDL and FHL tendons is EXPECTED (neurovascular bundle, not modelled); '
              'a window directly between TP and FHL with no FDL means a MISSING structure if FDL is absent from the build'),
    dict(id='anterior_supramalleolar', sources=['SP_PTA', 'SP_CALF'],
         order_medial_to_lateral=['tibialis anterior', 'extensor hallucis longus', 'extensor digitorum longus', 'fibularis tertius'],
         non_muscle=['anterior tibial artery', 'deep fibular nerve'],
         rule='a narrow window beside the anterior tibial vessels/deep fibular nerve is expected; a broad window lateral to EHL where '
              'EDL/FT should lie points to a missing EDL (if absent) rather than a route defect of TA/EHL'),
]

NEIGHBOURHOODS = [   # v1.4, textbook only: what a window in a muscle-only model may legitimately show (Lead #8130799860)
    dict(id='femoral_triangle', sources=['SP_FEMTRI', 'SP_ANT', 'SP_MED'],
         borders=dict(superior='inguinal ligament (no label/surface)', lateral='sartorius (medial border)', medial='adductor longus'),
         floor=dict(lateral=['iliacus', 'psoas_major'], medial=['pectineus', 'adductor_longus']),
         roof='fascia lata (not modelled)', contents_non_muscle=['femoral nerve', 'femoral artery', 'femoral vein', 'lymphatics', 'fat'],
         rule='a window inside these borders, superficial to the floor, is EXPECTED (non-muscle contents/fat); a window through the '
              'lateral floor anterior to the hip capsule means MISSING iliopsoas if it is absent from the model, not a TFL/RF route defect'),
    dict(id='anterolateral_hip', sources=['SP_TFL', 'SP_RF', 'SP_GMIN', 'SP_SART'],
         layers_superficial_to_deep=['fascia lata / iliotibial tract (not modelled)', 'tfl (lateral), sartorius (medial)',
                                     'rf_direct (AIIS) and rf_reflected (superior acetabular ridge)', 'gmin anterior fibres, hip capsule'],
         rule='a window LATERAL to sartorius between tfl, rf and gmin/gmed, all present in the model, points to a route/shape defect of '
              'those profiles; do not fill it with iliopsoas, which lies medial to sartorius at this level'),
]

LEG_CHECKLIST = dict(   # v1.6 (Lead #8131106889): expected leg muscles per compartment, textbook; presence in candidate builds is Lead's to confirm
    sources=['SP_PTA', 'SP_LEGPOST', 'SP_CALF'],
    compartments=dict(anterior=['tibialis_anterior', 'extensor_hallucis_longus', 'extensor_digitorum_longus', 'fibularis_tertius'],
                      lateral=['fibularis_longus', 'fibularis_brevis'],
                      superficial_posterior=['gastrocnemius_medial', 'gastrocnemius_lateral', 'soleus', 'plantaris'],
                      deep_posterior=['popliteus', 'flexor_digitorum_longus', 'flexor_hallucis_longus', 'tibialis_posterior']),
    reported_in_journal_through='#8133123007: TA, SOL, gastrocnemius, Achilles junction; D.27 TP + fibularis longus/brevis/tertius; D.32 EHL, FHL',
    not_instantiated_D34='extensor_digitorum_longus, flexor_digitorum_longus, popliteus, plantaris; rectus femoris one profile (no separate reflected head) - Anatomy live inventory #8133993670 (implementation coverage gap, not donor absence)',
    note='plantaris may be absent as a normal variant; fibularis tertius is variable')

GLUTEAL_COVERAGE = dict(   # v1.7 (owner remark via Lead #8139084549, #8139137424): what may legitimately show around GMax/GMed
    sources=['SP_GMED', 'SP_GMAX', 'EL_GFAS'],
    facts=['gluteus medius: posterior third covered by gluteus maximus, anterior two-thirds superficial, covered only by deep fascia '
           '(gluteal aponeurosis) between the iliac crest and the upper border of gluteus maximus',
           'gluteus medius covers the gluteal surface of the ilium between anterior and posterior gluteal lines and covers gluteus minimus',
           'gluteus maximus arises from posterior ilium behind the posterior gluteal line, lateral sacrum, sacrotuberous ligament and lumbar fascia'],
    rules=['a lateral GMed contour above/anterior to GMax is EXPECTED (aponeurosis not modelled); do not enlarge GMax to cover it',
           'bare iliac bone between crest and GMax upper border means incomplete GMED coverage of the gluteal surface, not a GMax defect',
           'the dorsal sacrum medial to the GMax origins is not covered by gluteal muscles (fascia/back muscles, not in this model); '
           'a midline sacral strip is expected, its WIDTH depends on where the GMax sacral origin line lies (Anatomy)',
           'visible GMin at the GMed/TFL junction in deep flexion: check GMed anterior border and TFL before thickening GMin'])

DEEP_ROTATORS = dict(sources=['SP_PIRI', 'SP_GEM'],
    muscles=['piriformis', 'superior_gemellus', 'obturator_internus', 'inferior_gemellus', 'quadratus_femoris', 'obturator_externus'],
    notes=['gemelli and obturator internus converge into a conjoined tendon (triceps coxae)', 'all lie deep to gluteus maximus'],
    rule='the subgluteal space deep to GMax and posterior to the hip capsule holds these plus the sciatic nerve and vessels; with only QF '
         'modelled, windows between GMax and the capsule above QF are MISSING rotators/nerve, not a QF or GMax shape defect')

FOOT_CHECKLIST = dict(sources=['SP_FOOTM', 'SP_FOOTV'],
    dorsal=['extensor_digitorum_brevis', 'extensor_hallucis_brevis'],
    plantar_layers={'1': ['abductor_hallucis', 'flexor_digitorum_brevis', 'abductor_digiti_minimi'],
                    '2': ['quadratus_plantae', 'lumbricals_1_4', 'FHL and FDL tendons'],
                    '3': ['flexor_hallucis_brevis', 'adductor_hallucis (oblique and transverse heads)', 'flexor_digiti_minimi_brevis'],
                    '4': ['plantar_interossei_3', 'dorsal_interossei_4', 'TP and fibularis longus tendons']},
    superficial='plantar aponeurosis (connective tissue, not muscle)',
    dependencies=['quadratus plantae inserts on the FDL tendon and lumbricals arise from the FDL tendons: layer 2 cannot be routed before FDL exists',
                  'FDB tendons split at the proximal phalanges and FDL tendons pass through the split to the distal phalanges: FDB distal paths depend on FDL',
                  'FHL tendon runs between the heads of FHB; TP and fibularis longus tendons belong to layer 4 / deep plantar course'],
    order_proposal='FDL (leg belly + tendons) -> quadratus plantae and lumbricals -> FDB split over FDL -> deep layer tendons')

# v1.8: coverage of the owner goal "both lower limbs from pelvis to feet" (28.12), reconstructed ONLY from journal statements.
# status: present = reported instantiated in a candidate build (ref = journal comment); missing = reported not instantiated;
# not_reported = never mentioned (absence not established). Per side; experimental builds, not acceptance.
COVERAGE = dict(as_of='#12 #8153648335 (C76 review)', rule='journal statements only; Lead/Anatomy confirm', items={
    'gluteus_maximus': ('present', '#8098874522 / C46 #8144919471'), 'gluteus_medius': ('present', 'C44 #8144588502'),
    'gluteus_minimus': ('present', 'D.4 #8102865996'), 'tensor_fasciae_latae': ('present', 'D.9 #8113527558'),
    'piriformis': ('present', 'C38 #8139624211'), 'superior_gemellus': ('present', 'C39 #8143758522'), 'inferior_gemellus': ('present', 'C39 #8143758522'),
    'obturator_internus': ('present', 'C39 #8143758522'), 'obturator_externus': ('present', 'C39 #8143758522'), 'quadratus_femoris': ('present', 'D.19 #8129763673'),
    'iliacus': ('present', 'D.34 #8131672791 (experimental)'), 'iliocapsularis': ('present', 'D.26 #8131106889, not a substitute for iliopsoas'), 'psoas_major': ('trial', 'C67 #8150394216 merged with iliacus into one shell per side (iliacus_R/L), continuous distal loop; tendon path / lesser trochanter not confirmed; earlier REVISE #8148318970'),
    'pelvic_floor': ('present', 'C37 #8139507963 (3 paired + puborectalis + raphe)'),
    'sartorius': ('present', 'D.9 #8113527558'), 'rectus_femoris_direct': ('present', 'single profile, #8133993670'),
    'rectus_femoris_reflected': ('trial', 'C71 #8150954990 merged with direct head and belly per side, author check; C76 fork under review #8153648335'), 'vastus_lateralis': ('present', ''), 'vastus_medialis': ('present', ''),
    'vastus_intermedius': ('present', '#8118320784'), 'articularis_genus': ('trial', 'C63 #8147918430 unsaved trial, not accepted (#8148054478)'),
    'pectineus': ('present', 'D.6 #8106036339'), 'adductor_longus': ('present', 'D.6'), 'adductor_brevis': ('present', 'D.6'),
    'adductor_magnus': ('present', 'single profile + proximal bundle D.26 #8131106889; split per marking_criteria open'), 'gracilis': ('present', 'D.6'),
    'biceps_femoris_long': ('present', 'D.5 #8105874591'), 'biceps_femoris_short': ('present', 'D.5'), 'semitendinosus': ('present', 'D.5'), 'semimembranosus': ('present', 'D.5'),
    'tibialis_anterior': ('present', 'D.9 #8113527558'), 'extensor_hallucis_longus': ('present', 'D.32 #8131484935'),
    'extensor_digitorum_longus': ('present', 'C56 #8146980891 bilateral (author scoped)'), 'fibularis_tertius': ('present', 'D.27 #8131242591'),
    'fibularis_longus': ('present', 'D.27'), 'fibularis_brevis': ('present', 'D.27'),
    'gastrocnemius_medial': ('present', '#8133993670'), 'gastrocnemius_lateral': ('present', '#8133993670'), 'soleus': ('present', '#8133993670'),
    'plantaris': ('trial', 'C69 #8150674082 R/L, author check; heel attachment variant open'), 'popliteus': ('present', 'C58 #8147243493 experimental, acceptance open'),
    'tibialis_posterior': ('present', 'D.27'), 'flexor_hallucis_longus': ('present', 'D.32'), 'flexor_digitorum_longus': ('present', 'C52 #8146498379 four branches; C55 #8146885327 FDB split; QA scoped PASS #8147085231'),
    'extensor_digitorum_brevis': ('present', 'C57 #8147084765 (slips II-IV)'), 'extensor_hallucis_brevis': ('present', 'C57 #8147084765'),
    'abductor_hallucis': ('present', 'C43 #8144216065'), 'flexor_digitorum_brevis': ('present', 'C50 #8146134187 (4 slips, no split)'), 'abductor_digiti_minimi': ('present', 'C43'),
    'quadratus_plantae': ('present', 'C52 #8146498379 both heads; FDL/FHL slip topology open #8146891047'), 'lumbricals': ('present', 'C52 #8146498379 four per foot; extensor-expansion link open #8146891047'),
    'flexor_hallucis_brevis': ('present', 'C43'), 'adductor_hallucis': ('present', 'C43'), 'flexor_digiti_minimi_brevis': ('present', 'C43'),
    'interossei': ('present', 'C43'),
    'abdominal_wall': ('not_reported', 'owner approved scope 28.12; see abdominal_wall'),
    'perineal_and_genital_muscles': ('not_reported', 'status held per Lead #8151305610; C76 REVIEW #8153648335 draft surfaces: perineal body, superficial transverse perineal (paired), external anal sphincter inferior ring only (deep/superficial parts may belong to puborectalis, DOI 10.1371/journal.pone.0132226)'),
    'connective': ('partial', 'achilles present; gluteal aponeurosis trial C47 #8145453882; iliotibial tract partial C59 #8147392735 (separate material, no full fascia), retinacula, plantar aponeurosis, quadriceps/patellar tendons as separate structures not reported'),
})

# Lead #8148054478: separate surface presence, path check and attachment confirmation
INDEPENDENT_PATH = {'flexor_digitorum_longus': 'QA #8147085231 (C55, scoped)', 'flexor_digitorum_brevis': 'QA #8147085231 (C55 III-IV, scoped)',
                    'psoas_major': 'QA #8148624145 (C62, scoped numeric; continuity REVISE)'}
def coverage_axes():
    out = {}
    for k, (st, note) in COVERAGE['items'].items():
        surf = {'present': 'present', 'partial': 'partial', 'trial': 'trial'}.get(st, st)
        path = INDEPENDENT_PATH.get(k, 'author_only' if st in ('present', 'partial', 'trial') else 'n/a')
        out[k] = dict(surface=surf, path_check=path,
                      attachments='not_confirmed' if st in ('present', 'partial', 'trial') else 'n/a', note=note)
    return out

GMAX_ATTACHMENT_PATHS = dict(   # candidate ordered paths for the differentiating tests of #8155035123 (Trainer #8155908366 asks Anatomy to define)
    status='Anatomy #8156445288: Anetai et al. 2025 (DOI 10.1038/s41598-025-05361-x, = PMC12214855) as preferred EXPERIMENTAL structural hypothesis, not donor truth; alternative kept if donor evidence conflicts; no coordinates or thresholds',
    topology_status='Anatomy #8158111105: ACCEPT qualitative topology with the GMed fascia origin added; footprints, soft origins, paths, parameters UNKNOWN',
    tool_checks=['Lead #8158390810: point_tri_dist agreed with all 108 Anatomy measurements within 0.0001 mm; first real runs C86/C105 (aggregates in #8158390810, #8158683970)'],
    tool='gmax_tests.py: origin_continuity (bone segments measured, soft segments UNKNOWN) and normal_coverage (local bins, no global fraction); run privately by Lead/Nord on Anatomy masks',
    sources=['PMC12214855 (25 fixed elderly donors; division not histologically confirmed)', 'SP_GMAX'],
    origin_path_superior_portion=['pelvis: posterior gluteal line / posterior part of the iliac crest (bone)', 'gluteus medius fascia (soft, separate fibrous origin; Anatomy #8158111105, Barker et al. 2014 DOI 10.1002/ca.22233; not attachment across the whole GMed)', 'thoracolumbar fascia / erector spinae aponeurosis (soft)',
                                  'sacrum: dorsal-lateral surface (bone)', 'posterior sacroiliac ligament (soft)', 'sacrotuberous ligament, upper half (soft)'],
    origin_path_inferior_portion=['sacrum: lower dorsal-lateral part (bone)', 'coccyx: lateral margin (bone)', 'sacrotuberous ligament, middle-lower part (soft)'],
    insertion_targets=['superior portion: plate-like distal tendon mostly to the gluteal tuberosity of the femur (bone), remainder to the iliotibial tract (soft)',
                       'inferior portion: complex of lateral femoral intermuscular septum, superior-portion tendon and vastus lateralis proximal tendon (soft); minimal ITT'],
    test_notes=['test (a) measures continuity only along the BONE segments; soft segments need their own surfaces before they can be tested',
                'scheme chosen experimentally per Anatomy #8156445288; inferior portion reaches the septum complex, not a second bony insertion',
                'frames per Trainer #8157698474: k0, k35/36 (ring-area minima), k60, k87/88 (length maxima), k135; point-like end rings persist on all keys'])

PERINEUM_GENITAL = dict(   # v1.9: owner 28.12 "not enough genital muscles"; textbook only, donor is male (VHM), sex variants noted
    sources=['SP_SPS', 'SP_PBODY', 'SP_PFD', 'SP_SCROT', 'SP_INGL'],
    superficial_perineal_pouch=['ischiocavernosus (ischial tuberosity/ischiopubic ramus -> crus)', 'bulbospongiosus (perineal body/median raphe -> bulb)',
                                'superficial_transverse_perineal (ischial tuberosity -> perineal body)'],
    deep_perineal_pouch=['deep_transverse_perineal', 'external_urethral_sphincter (female: compressor urethrae, sphincter urethrovaginalis)'],
    anal_triangle=['external_anal_sphincter (attaches posterolaterally to the perineal body, anococcygeal ligament)'],
    perineal_body='fibromuscular central tendon between anus and bulb; bulbospongiosus, transverse perineals, external anal sphincter and part of levator ani converge on it',
    perineal_membrane='connective layer separating deep and superficial pouches (not muscle)',
    cremaster=['lateral part: from internal oblique and middle third of the inguinal ligament', 'medial part: from the pubic tubercle',
               'surrounds the spermatic cord and testis; requires spermatic cord / inguinal canal context (male); female homologue: fibres along the round ligament'],
    dependencies=['perineal muscles need the ischiopubic rami, ischial tuberosities and a perineal body anchor; with levator ani/raphe already present (C37) they attach below it',
                  'cremaster needs internal oblique and inguinal ligament (abdominal wall is outside the current lower-limb scope)'],
    status='not_reported in journal through #12 #8146315067 (C37 has levator ani parts, coccygeus, puborectalis and raphe only)')

ABDOMINAL_WALL = dict(   # v2.0: owner 28.12 approved adding the abdominal wall together with the cremaster; textbook only
    sources=['SP_AAW', 'SP_INGL', 'SP_SCROT'],
    layers_superficial_to_deep=['external_oblique (lower ribs -> iliac crest, linea alba, pubis; lower edge folds into the inguinal ligament)',
                                'internal_oblique (from iliac crest/thoracolumbar fascia/lateral inguinal ligament; lower fibres give the cremaster)',
                                'transversus_abdominis (deepest layer; with internal oblique forms the conjoint tendon to the pubic crest)'],
    anterior=['rectus_abdominis (in the rectus sheath, either side of the linea alba)', 'pyramidalis (inconstant)'],
    connective=['linea alba', 'rectus sheath', 'inguinal ligament', 'superficial and deep inguinal rings / inguinal canal', 'spermatic cord coverings: external spermatic fascia, cremasteric fascia, internal spermatic fascia'],
    cremaster='see perineum_genital.cremaster; built after internal oblique and the inguinal canal',
    order=['inguinal ligament + external oblique lower part', 'internal oblique', 'transversus abdominis', 'inguinal canal/spermatic cord', 'cremaster', 'rectus abdominis'],
    scope_note='extends the lower-limb scope upward to the inferior abdominal wall; superior attachments to ribs require thorax context',
    status='owner_approved_scope 28.12; not_reported in model')

MARKING_CRITERIA = [   # v1.4 (Lead #8129763673): criteria only, no donor data; Anatomy decides on the donor
    dict(structure='adductor_magnus', sources=['SP_ADM', 'EL_ADM', 'TAK14'],
         split='at least two profiles: am_adductor (pubic/ischial ramus -> gluteal tuberosity/linea aspera) and am_ischiocondylar '
               '(ischial tuberosity -> adductor tubercle); optionally AM1 (most proximal portion, architecturally distinct per TAK14)',
         boundary='by origin (ramus vs tuberosity) and insertion (linea aspera vs adductor tubercle); the adductor hiatus lies between '
                  'the aponeurotic linea-aspera insertion and the tendon to the adductor tubercle',
         check='length change per profile separately; the ischiocondylar part lies behind the hip flexion axis and lengthens with '
               'flexion, the pubofemoral part changes much less (geometric expectation, not a measurement)'),
    dict(structure='vastus_intermedius', sources=['SP_ANT', 'SP_QUAD'],
         split='belly vs tendon: belly on anterior/lateral femoral shaft deep to rectus femoris, between vl and vm; tendon = deep layer '
               'of the quadriceps tendon to the patellar base',
         boundary='belly ends at the musculotendinous junction proximal to the patellar base; length change of the envelope beyond it is '
                  'tendon wrapping over the condyles, not belly stretch',
         check='report belly length and tendon length separately; no part of the belly may enter the intercondylar notch'),
]

PATH_PROPOSALS = [   # Claude's proposals for later path work; NOT data and not wired anywhere
    dict(structures=['gmax'], candidate='wrap over ischial tuberosity / greater trochanter in deep hip flexion', status='PROPOSAL'),
    dict(structures=['rf_direct', 'rf_reflected', 'vl', 'vm', 'vi'], candidate='quadriceps tendon over femoral condyles / trochlea; '
         'patella keeps its own transform, patellar ligament separate segment', status='PROPOSAL'),
]

LINK_CONSTRAINTS = {
    'patellar_ligament': dict(status='UNKNOWN', ref='#7883154190',
        rule='do NOT render as a straight tube between candidate centroids: all 8 distinct candidate direct chords cross the tibia '
             'on 395-455/571 keys; needs a separate patella->tibia route with verified attachment boundary and superficial departure, '
             'reviewed over the full cycle; never fixed by moving the skeleton or hiding crossings'),
    'iliotibial_tract': dict(status='UNKNOWN', ref='#7882129667', rule='surface presence in seek2 unconfirmed; display only as labelled conditional'),
}

LABEL_INVENTORY = dict(ref='#7884108594', method='check_input.py find_labels on exact seek2 (QA); name labels only, no geometry',
    separate_labels_found=dict(pelvis='slots 127/128', sacrum='slot 107', femur='19/40', patella='20/41', tibia='0/21', fibula='1/22'),
    no_separate_label=['ilium', 'ischium', 'pubis', 'coccyx', 'iliotibial_tract', 'thoracolumbar_fascia', 'sacrotuberous_ligament',
                       'patellar_ligament'],
    caveat='absence of a label is not absence in a confluent surface (pelvis mesh presumably carries ilium/ischium/pubis)')

OPEN_CHECKS = [
    'sacrum (slot 107) moves RIGIDLY with pelvis 127/128 on the exact seek2 replay (Anatomy #7884772191: constant relative transform, residual 2.8e-16) -> one pelvis segment; but its LOCAL frame differs (~14 deg rotation): sacral-local landmarks must be converted with the fixed sacrum->pelvis transform, never used directly as pelvis-local',
    'coccyx, thoracolumbar fascia, sacrotuberous ligament, iliotibial tract, patellar ligament: no separate labels in seek2 (#7884108594) -> Gmax fascial/ligamentous origin and the ITT branch are conditional, not mounted on a surface',
    'ilium/ischium/pubis: no separate labels; landmarks refer to regions of the pelvis mesh (Anatomy to mark)',
    'all donor attachments, path points and shapes: UNKNOWN pending Anatomy labels and MRI comparison (MUSCLE-04 rule)',
]


def build():
    return dict(schema='muscle05.registry.v1', side='right', scope='TEXTBOOK_STRUCTURE_ONLY: no coordinates, no donor attachments, no forces',
                refs=dict(owner='#7881836379', claude='#7882129667', anatomy=['#7882403374', '#7883154190', '#7884772191'], nord='#7882615924'),
                segments=SEGMENTS, joints={k: list(v) for k, v in JOINTS.items()}, links={k: list(v) for k, v in LINKS.items()}, link_constraints=LINK_CONSTRAINTS, label_inventory=LABEL_INVENTORY,
                structures=STRUCTURES, neighbourhoods=NEIGHBOURHOODS + NEIGHBOURHOODS_V16, leg_checklist=LEG_CHECKLIST, coverage=COVERAGE, coverage_axes=coverage_axes(), perineum_genital=PERINEUM_GENITAL, gmax_attachment_paths=GMAX_ATTACHMENT_PATHS, abdominal_wall=ABDOMINAL_WALL, gluteal_coverage=GLUTEAL_COVERAGE, deep_rotators=DEEP_ROTATORS, foot_checklist=FOOT_CHECKLIST, marking_criteria=MARKING_CRITERIA, path_proposals=PATH_PROPOSALS, open_checks=OPEN_CHECKS, sources=SOURCES)


if __name__ == '__main__':
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'structures.right.json')
    with open(out, 'w', encoding='utf-8') as f: json.dump(build(), f, ensure_ascii=False, indent=1); f.write('\n')
    print(out, len(STRUCTURES), 'structures')

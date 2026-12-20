# ENGINE-01 A · Регистрация правой цепи seek2 B

**20.12.2026 · Остановка до расчёта bind.** Для слотов `128, 19, 0` установлены
экземпляры и смысл мировых матриц. В проверенных источниках отсутствует выбор
корня и нейтрали для этой версии B. Родители в B остаются `UNKNOWN`.
Число проверенных ключей FK равно 0 из 571, остатки `null`. Старый контракт
содержит эти же ID. Он задаёт родство только для другого движения.

[Задача][task] · [План §06][plan] · [Указатель][map] · [Независимая QA][qa]

## Что установлено для B

Для seek2 `6cce7c4bc7c740054083758b78b2b685918fd142` QA зафиксировала
SHA-256 B `69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae`.
QA подтвердила побитовое совпадение всех 42 нижних слотов с источником на 571 ключе.
Полный ID таза проверен в разрешённой среде. Здесь использованы только
открытые исходники и записи регистрации. Доступа к приватному архиву не запрашивали.
Проверку рядов движения не повторяли.

| Слот B | Экземпляр справа | Источник положения | Что отсутствует |
| --- | --- | --- | --- |
| 128 | Группа `pelvis`, `geometry = id`, полный ключ совпал с `upper[86]` | Преобразование регистрации c05 вокруг середины между тазобедренными суставами | Назначение корнем и зарегистрированная нейтраль B |
| 19 | `femur-r`, `geometry=femur`, группа `femur` | `bones_right.femur` | Родитель по полному ID и нейтраль B |
| 0 | `tibia-r`, `geometry=tibia`, группа `lower` | `bones_right.tibia` | Родитель по полному ID и нейтраль B |

Нумерация с нуля. У всех трёх `mirrorZ=false`. Для каждой версии canonical pose
хеш четырёх полей всех **160 записей** совпал с хешем таблицы B у QA.
Это проверка порядка, ID, ключей геометрии, групп и флагов. Байты буферов,
`rest` и родительские связи в этот хеш не входят.

[Входы par][inputs] и [привязка генератора][binding] фиксируют
сборщик `368d3b457df0e29b4f6a1fcdadd59a3671d813f2` и
производителя `52660aa992b9c9d488b968d9b26e6b4e219cdadf`.
Ряд ног первоначально записан в `a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661`
(blob `643b9b0ca99fe01cfcf00577054637bb0aa9ea2f`).
[Разбиение][slots] задаёт нижние слоты 0–41 и группу 107, 127, 128.
[Интегратор][frozen] и [запись B][coupled] сохраняют их исходные матрицы.
107 — крестец, 127 — левая половина таза. Общая операция движения сохраняет
разные локальные начала этих экземпляров. Она не задаёт, какой из них корень.

## Происхождение матрицы 128

1. В [зарегистрированном треке][archive] `rigReference=pronation`.
   [Расчёт обеих сторон][bi] умножает активное движение таза на
   `hip.sides[side].meshes.pelvis.restToWorld` каждой стороны.
   [Сборка осевого трека][soft] проверяет обе стороны относительно архивной
   стойки `soft-stance` и сохраняет её порядок ключей. Активное смещение
   относительно стойки равно `P(t) inv(P_ref)`. Матрица экземпляра уже
   переводит его локальные координаты в мир.
2. [Сборка r5][r5] [отбирает 118 ключей][extract] в исходном порядке,
   [сохраняет локальные координаты][local] и [ставит их после 42 нижних][concat].
   Прежние экземпляры таза из нижней поставки исключены. У ключа 86 из 118
   поля группы, модуля, тела и стороны равны `CTPelvis / fhs / pelvis / R`.
   Проверены полные строки ключей. Получаем 42 + 86 = 128.
3. [Код регистрации][spine] переносит центр сустава из отчёта по формуле
   `W_archive · inv(restToWorld) · centerM`. [Переход в симметричный мир][aligned]
   совмещает нормаль плоскости таза с +Z, учитывает её смещение и сохраняет
   высоту правой пятки. В r5 общее движение таза домножается справа на
   исходное положение конкретного экземпляра.
4. [MVP-11][mp11] сохраняет кадр при нулевом опускании. [Сборка c05][c05]
   [заменяет 115 записей][patch] по [явному списку][changed] без таза, крестца
   и ног. Из старого пакета текущая сборка использует регистрацию стойки.
   [Закреплённые входы][support] — c05 `3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c`
   (blob `bdb796e4981658004197f34541ecdd5084b69aea`) и r5
   `30e58d4082af49b1647e159bde86184be10ba068` (blob `85bf52bb3bce6464895726c453cdebf07c8142df`
   для ног и `0de37631ba7479eb6f0c37a2c475519e8ebd4657` для профиля таза).
5. В [коде par][guard] для c07s меняется проверка количества ключей с 481 на 571.
   [Регистрация и выбор ветви][par], [операция pose_change][transform] и
   [проверка локальных центров][hipanchor] дают для `i ∈ {107, 127, 128}` следующее выражение.

```text
W_i(t) = T(h(t)) Rz(θ_ref − θ(t)) T(−h_ref) W_i_c05
```

Здесь `h` — середина между `hip_centre_right` и `hip_centre_left`,
`θ` — `pelvis_pitch_deg`. Опорные значения взяты
из r5 `frames[0]` и `rows.control_95_5[0].pelvis_pitch_deg`. Текущие значения
дают par и LP2 `rows.candidate` в строке с тем же временем. `W_i_c05` берётся из
`frames[0].matrices[i]` c05. Это опора конкретной операции сборщика.
Объявление этой опоры нейтралью ENGINE для B отсутствует.

## Что означают 19 и 0

[При введении par][orig] и [у производителя][exporter] сохранён один и тот же
экспортёр, blob `6566ee19bbfb47eb231e8e2be33b70fcaeda1df6`. Матрицы 4 × 4
записаны по столбцам и переводят локальные координаты буфера в симметричный мир
по правилу `p_world = W_i · p_local`. Оси +X вперёд, +Y вверх, +Z вправо, середина таза
при z = 0. Единицы — метры и секунды. Углы источника в градусах,
`stance_dz_mm` делится на 1000.

```text
U     = STANCE
W     = Tcal · inv(fore)
Rf    = rot_about(TAX, kc, tibrot) · rot_about(ka, kc, −knee_flex)
W_19  = U · W · Rf
W_0   = U · W · A0[0]
```

- `U` задаёт разворот вокруг пятки и боковое смещение. [Решение опоры][chain]
  использует [Tcal с учётом настройки опоры][ground]. [Расчёт Rf][sym] берёт
  `kc, ka` из отчёта о правом колене, центр бедра — из отчёта о тазобедренном суставе.
- [Исходная нижняя поставка][r3] совпадает по `dataSha256` с [lower.js в r5][pins].
  [Экспорт буферов][lower] использует для бедра точки, уже выраженные в
  [мировой системе отсчёта донора][donor]. Для них произведение активных
  преобразований сразу даёт полное отображение в мир. Повторное умножение
  на изолированную `restToWorld` изменило бы систему входных точек.
- У большеберцовой кости локальный буфер. `A0[0]` уже включает его размещение
  в системе донора по [нулевому углу атласа][sweep] через [Leg][stance].
  [Перечень входов][fetch] фиксирует [атлас][atlas], [бедро][hips] и [колено][knee].
  [Умножение на meshBase][hmodel] и [проверка donor zero][kmodel] относятся к
  изолированным исследованиям. Это отдельные системы регистрации.
- Сборщик получает три мировых положения без модели родителей ENGINE.
  В этих формулах нет передачи позы от слота 128 к 19 и от 19 к 0.

## Какие определения уже существуют

| Источник | Установлено | Предел применимости |
| --- | --- | --- |
| [Топология тела][top], [правая нога][leg], blob `47ff56cf580752b3b8274b20da50673d1855577b` | `ground → sacrum → pelvis → femur_r → tibia_r` через `ground_sacrum`, `pelvis_sacrum`, `hip_r`, `walker_knee_r` | В файле указан статус «только топология». [Выбор поясничной ветви][lumbar] начинается с `lumbar5`. Тело `pelvis` не выбирает экземпляр справа. |
| [Контракт e91dccb][history] и [проба v5d][v5d] | Полные ID действительно совпали с 128 → 19 → 0. Правый таз — внешний мировой корень, `hip_r` и `knee_r` задают две связи. | 337 ключей. Генератор прямо выбирает нулевую строку старого контроля. Подтверждения такого выбора для B нет. |
| [v1][v1] и [v2][v2] формата `claude-canonical-pose/1` | [Сборка нейтрали][candidate] и [запись rest][schema] берут e91dccb и применяют c03 либо c05 соответственно, коррекцию стопы и симметрию верха. v2 в efbbb27 и 52660aa имеет один blob. | [Решение владельца][owner] разрешило v2 как экспериментальный вход. [Исполненная цепь][demo] — поясничная. [Её код][mount] не назначает 128 родителем 19, а 19 родителем 0. Ни версия нейтрали B, ни связи экземпляров из этого не следуют. |

## Что нужно для одного прогона

| Поле | Состояние для seek2 B | Кто может предоставить |
| --- | --- | --- |
| Версия донора, регистрации и локальных буферов | Известны ссылки на исходники, системы и ключи. Нет единой записи о применимости к точному B с идентификаторами и хешами этих трёх буферов. | Lead связывает версии B и модели. Claude подтверждает регистрацию производителя, Anatomy может проверить локальные крепления. |
| `parentId` для полного ID 128 | `UNKNOWN`. Нужно явно выбрать мировой корень либо указать родительское тело, его систему и преобразование. При сокращении цепи требуется определить роль `ground`, крестца 107 и второй половины таза 127. | Lead фиксирует смысл корня в модели после подтверждения у Claude. |
| `parentId` для `femur-r` и `tibia-r` | Оба `UNKNOWN`. Нужны две явные связи по полным ID в той же версии модели и соответствие тела, экземпляра и стороны. | Lead и Claude. |
| `N_world` для 128, 19, 0 | Все три `null`. Нужна версия и хеш выбранной нейтрали, запись по каждому полному ID и подтверждение совпадения локальных систем. | Claude указывает источник, Lead закрепляет применимость к B. |
| Исходный `W_128(t)` | Маршрут установлен по коду. Для расчёта потребуются мировые положения из точного B в разрешённой среде. Совпадение 19 и 0 уже проверено QA. | Lead или уполномоченная QA читает существующий B на месте, без передачи матриц. |

После получения этих записей Lead сможет проверить единственность источника,
родителей и отсутствие циклов. По [§06][plan] из нейтрали один раз вычисляют
`Bᵢ = inv(Nₚ) Nᵢ`. На каждом ключе вычисляют `Δᵢ = inv(Wₚ) Wᵢ inv(Bᵢ)` и
`Ŵᵢ = Ŵₚ Δᵢ Bᵢ`, используя уже восстановленного родителя. Единичная матрица
мира допустима только для явно объявленного корня. Сохраняются исходные
коэффициенты и прежняя мировая интерполяция. QA независимо проверяет все
571 ключ и удержание на ключе 285 с 2 до 2,5 с. Совпадение при обратной сборке
само по себе не доказывает выбор родителя или нейтрали.

## Как повторить проверку метаданных

Входы — только перечисленные открытые JSON в деревьях соответствующих ревизий.
Достаточно их исходных байтов с сохранением путей. Команда проверяет Git blob
каждого файла, сравнивает ключи и хеш таблицы. Значения матриц не используются.

- `G` — `52660aa992b9c9d488b968d9b26e6b4e219cdadf`.
- `T` — `6309a8e16901ff50dd711ded0eb6657ea7ecd2bf`.
- `H` — `f3a5a607dc7fe99ad9018e5f69f1261878ec3343`.

<details>
<summary>Команда для Python 3.10+ без сети</summary>

```sh
python3 -I -B - "$G" "$T" "$H" <<'PY'
import hashlib, json, sys
from pathlib import Path

def require(ok):
    if not ok:
        raise SystemExit("STOP: metadata mismatch")

def read(path, oid):
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode()
    require(hashlib.sha1(header + raw).hexdigest() == oid)
    return json.loads(raw)

G, T, H = map(Path, sys.argv[1:])
results = Path("experiments/ankle-recalibration/results")
track = read(T / "ct-bilateral-axial-track.json", "5340da57e39fb939b08fafeba86af2205f2d4530")
hist = read(H / results / "engine_leg_contract_e91dccb.json", "0d3795e13994fe537e11e856ef8476c4924904a8")
rig = read(G / "unified-rig/topology.json", "47ff56cf580752b3b8274b20da50673d1855577b")
edges = [(j["joint"], j["parent"], j["child"]) for j in rig["joints"]]
for edge in [("ground_sacrum", "ground", "sacrum"), ("pelvis_sacrum", "sacrum", "pelvis"),
             ("hip_r", "pelvis", "femur_r"), ("walker_knee_r", "femur_r", "tibia_r")]:
    require(edges.count(edge) == 1)
keys = track["meshKeys"]
require(track["rigReference"] == "pronation" and len(keys) == len(set(keys)) == 160)
groups = {"AAH", "CTNeck", "CTPelvis", "CTShoulder", "CTSkull", "CTThorax"}
upper = [k for k in keys if json.loads(k)[0] in groups]
require(len(upper) == 118 and all(json.loads(k)[5] == "mesh" for k in upper))
require(json.loads(upper[86])[:4] == ["CTPelvis", "fhs", "pelvis", "R"])
fields = ("id", "geometry", "group", "mirrorZ")
target = "41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8"
for v, oid in [(1, "722f1d54a75b56f25ad0dbaa037872caeeb6c2dc"), (2, "171fb33685170a5ac3fda88f97da4e7160d76b2f")]:
    pose = read(G / results / f"canonical_pose_v{v}.json", oid)
    rows = [{k: row[k] for k in fields} for row in pose["meshes"]]
    ids = [m["id"] for m in rows]
    require(len(ids) == len(set(ids)) == 160 and ids[42:] == upper)
    require(rows[128]["geometry"] == ids[128] and rows[128]["group"] == "pelvis")
    for slot, name in [(19, "femur"), (0, "tibia")]:
        require(ids[slot] == name + "-r" and rows[slot]["geometry"] == name)
    require(all(rows[i]["mirrorZ"] is False for i in (128, 19, 0)))
    raw = json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    require(hashlib.sha256(raw).hexdigest() == target)
    require(hist["root"]["id"] == ids[128])
    old = [(j["id"], j["parent"], j["child"]) for j in hist["joints"]]
    require(old.count(("hip_r", ids[128], ids[19])) == 1)
    require(old.count(("knee_r", ids[19], ids[0])) == 1)
print("TABLES=2 MATCH=160 UPPER_ORDER=118 HISTORICAL_EDGES=2 B_BIND=UNKNOWN")
PY
```

</details>

На CPython 3.12.14 получено `TABLES=2 MATCH=160 UPPER_ORDER=118 HISTORICAL_EDGES=2 B_BIND=UNKNOWN`.

[task]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7895799500
[qa]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7895676448
[map]: https://github.com/AlexBorovinskiy/home-workouts/blob/eb44d93d5bfad99bc1ef5c812a06d4329438b3e4/knowledge/ROUTING.md#L6
[plan]: https://github.com/AlexBorovinskiy/home-workouts/blob/749e2b8a073a6e6d46a46cbbd650aef2aaf48980/MASTER_PLAN_RU.md#L125-L150
[inputs]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_sources.json
[binding]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_binding.json
[slots]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/phase_inputs.py#L21-L26
[frozen]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L76-L80
[coupled]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_coupled.py#L80-L106
[guard]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L68-L122
[support]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/build.py#L29-L35
[par]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L37-L80
[transform]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07/build.py#L33-L43
[hipanchor]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/phase_inputs.py#L188-L205
[c05]: https://github.com/AlexBorovinskiy/home-workouts/blob/3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c/frontal-chain-c05/README.md#L3-L10
[patch]: https://github.com/AlexBorovinskiy/home-workouts/blob/00d58361cd247c5cd0a76e1eeea911b25f6a342a/qa/apply-squat-mvp-frontal-chain-forefoot.mjs#L60-L81
[changed]: https://github.com/AlexBorovinskiy/home-workouts/blob/efbbb27017bf62e658f18766b3cf7800718b36ae/experiments/ankle-recalibration/analysis/frontal_chain.py#L136-L145
[mp11]: https://github.com/AlexBorovinskiy/home-workouts/blob/d26eef6278f7f733d814ddcf9f767ed4de9814e0/qa/apply-squat-mvp-lumbopelvic.mjs#L97-L134
[archive]: https://github.com/AlexBorovinskiy/home-workouts/blob/6309a8e16901ff50dd711ded0eb6657ea7ecd2bf/README.md#L3-L10
[soft]: https://github.com/AlexBorovinskiy/home-workouts/blob/166e1f5877b140d739d8130f31cf493c99ef2b72/qa/ct-bilateral-axial-track.mjs#L24-L85
[bi]: https://github.com/AlexBorovinskiy/home-workouts/blob/148e0d1bd6dbb2aaa94b28b77461c85a7eab19bb/qa/ct-bilateral-articulation.mjs#L64-L96
[r5]: https://github.com/AlexBorovinskiy/home-workouts/blob/b57fb9a0ae7f23ec92a85c5823fdbcf73d2de3f5/README.md#L10
[aligned]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/build-squat-mvp.mjs#L50-L62
[spine]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-v5d-r4-spine.mjs#L50-L117
[concat]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/build-squat-mvp.mjs#L104-L120
[extract]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-v5d-upper-assets.mjs#L3-L18
[local]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-v5d-upper-assets.mjs#L66-L102
[r3]: https://github.com/AlexBorovinskiy/home-workouts/blob/d7de2e6a5a7c49f88b7e3d2f56f496e25ff2f375/source.json
[lower]: https://github.com/AlexBorovinskiy/home-workouts/blob/78598b10cf9cf6ca6dcac7c84fae451570a61d7b/experiments/ankle-recalibration/replay/export.py#L55-L82
[pins]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/build-squat-mvp.mjs#L9-L19
[donor]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/tools/fetch_vhm_world.py#L27-L49
[fetch]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/fetch-inputs.sh#L6-L36
[hips]: https://github.com/AlexBorovinskiy/home-workouts/blob/169b76f07659ab42af49269371012bfa35414e73/source.json
[knee]: https://github.com/AlexBorovinskiy/home-workouts/blob/cb860438a6498595b1bd66e86429b87ef08df60e/source.json
[atlas]: https://github.com/AlexBorovinskiy/home-workouts/blob/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/source.json
[hmodel]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/qa/ct-hip-audit.mjs#L16-L26
[kmodel]: https://github.com/AlexBorovinskiy/home-workouts/blob/2269c81675155d438023bb89f8a445e31508b85a/qa/ct-knee-audit.mjs#L46-L52
[exporter]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/export_frames.py#L4-L56
[orig]: https://github.com/AlexBorovinskiy/home-workouts/blob/a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661/experiments/ankle-recalibration/analysis/export_frames.py#L39-L56
[sym]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/squat_sym.py#L19-L45
[chain]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/chain3.py#L92-L94
[stance]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/stance.py#L19-L22
[sweep]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/sweep.py#L8-L12
[ground]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/grounding.py#L1-L19
[top]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/unified-rig/topology.json#L1-L24
[leg]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/unified-rig/topology.json#L586-L603
[lumbar]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-bilateral-lumbar-flex.mjs#L9-L34
[history]: https://github.com/AlexBorovinskiy/home-workouts/blob/f3a5a607dc7fe99ad9018e5f69f1261878ec3343/experiments/ankle-recalibration/analysis/engine_leg_contract.py#L1-L30
[v5d]: https://github.com/AlexBorovinskiy/home-workouts/blob/e396eb7052a9813cbecc2554d7244d0da37d4801/motion-core/v5d-profile.py#L73-L83
[candidate]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/canonical_pose.py#L18-L37
[schema]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/canonical_pose.py#L93-L102
[owner]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7517141982
[demo]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7521307642
[mount]: https://github.com/AlexBorovinskiy/home-workouts/blob/e396eb7052a9813cbecc2554d7244d0da37d4801/motion-core/ct-lumbar.mjs#L26-L55
[v2]: https://github.com/AlexBorovinskiy/home-workouts/blob/efbbb27017bf62e658f18766b3cf7800718b36ae/experiments/ankle-recalibration/results/canonical_pose_v2.json
[v1]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/results/canonical_pose_v1.json

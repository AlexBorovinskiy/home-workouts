# ENGINE-01 A · независимая стойка c05 для 107, 127 и 128

[22.12.2026 · локальные факторы правого бедра и перенос CT](#femur-factors) — отдельный вход для QA.

[22.12.2026 · проверка CT-центра со стороны обоих тел](#ct-hip) доступна отдельно от проверки стойки.

**21.12.2026 · SOURCE_ONLY.** Из исходной стойки рассчитаны **1 713** мировых матриц
на 571 ключе. С исходной seek2 B здесь сравнено **0** матриц, остатки `null`.
Архив B в разрешённом checkout отсутствует. Закрытые входы не запрашивались.

**У 127 и 128 разные полные ID, но побитово одинаковые матрицы стойки.**
Это проверено также отдельной упаковкой по 16 чисел из исходного JS.
После общего движения ряды этих двух слотов совпадают на всех ключах.
Матрица крестца 107 отличается. По движению нельзя выбрать родителя бедра.

## Порядок действий для QA и Lead

Из корня checkout. Проверено с Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0 и Git 2.56.1.
[Скрипт](witness.py) сам к сети не обращается. Нужна также неизменённая
[запись отпечатков](../engine-01-a-root-pelvis/seek2.pending.json) по её относительному пути.

```sh
D=experiments/engine-01-a-c05-witness
python3 -I -B "$D/test_witness.py" Synthetic -q
```

**Если у QA есть только оригинальная seek2**, достаточно вычислить независимый
отпечаток на уже разрешённой машине. `SEEK2_ZIP` обозначает существующий оригинал.
Команда проверяет SHA-256 всего архива, 25 уникальных записей и CRC, точный
`shoulder-replay.js`, происхождение, таблицу и часы. Содержимое JS читается как JSON.

```sh
python3 -I -B "$D/witness.py" --hash-seek2 "$SEEK2_ZIP"
```

Ожидается код 2 и `TARGET_DIGEST_ONLY`. Сверить `targetSha256` с опубликованным
`forwardSha256` ниже и отдельно хеши слотов. Нужны только хеши и счётчики.
Разница даже в одном бите меняет хеш. В таком случае нужен совместный численный прогон.

**Для расчёта по источникам** нужны семь точных публичных объектов. Если их ещё
нет и доступ к Git разрешён, из checkout этого репозитория можно выполнить
следующую отдельную команду. Объекты читаются по SHA без переключения ветки.

```sh
git fetch --no-tags --no-write-fetch-head --no-recurse-submodules origin \
  bdb796e4981658004197f34541ecdd5084b69aea \
  85bf52bb3bce6464895726c453cdebf07c8142df 0de37631ba7479eb6f0c37a2c475519e8ebd4657 \
  643b9b0ca99fe01cfcf00577054637bb0aa9ea2f 25e3f991596a0315fa88af70d2e71460b161cb2f \
  801b74f4ca4df1c44a4b1def681a536888f817a2 a34dd3a3784204b1da3cdc3610e96bd9f1683d22
python3 -I -B "$D/test_witness.py" --public -q
python3 -I -B "$D/witness.py"  # SOURCE_ONLY, код 2
```

**Для сравнения с B** на разрешённой машине выполнить команду с обоими входами.
Вместо локальной базы Git у `witness.py` можно указать `--source-dir "$PUBLIC_DIR"`
с семью файлами в одном каталоге под исходными именами из `PUBLIC`.

```sh
python3 -I -B "$D/witness.py" --seek2 "$SEEK2_ZIP"
```

Сначала фиксируется весь прогноз. Затем для 571 ключа проверяются исходные
метаданные, времена и матрицы B. Код 0 означает только численное равенство
всех коэффициентов по [проверке сборщика][routes]. Код 1 с `COEFFICIENTS_DIFFER`
возвращает число равных матриц, максимальный остаток коэффициента и сдвиг начала
в мм. Код 1 с `REJECTED` означает отказ до сравнения. Подстановки другого архива,
расчёта стойки по B или ослабления проверки после отказа нет.

## Проверенные источники и результат

- Дерево [c05][c05], путь `frontal-chain-c05/squat-r5-frontal-c05.zip`,
  [привязка сборщика][pin] и [проверка члена][member] совпали.
  ZIP 50 581 610 байт, SHA-256 `c9816dfa919a3dffd022f50e900dceaae0d17e3b44b516fa79b94fb80781cea6`.
  Уникальных записей 19, CRC проверены. `replay-data.js` содержит 9 993 831 байт,
  SHA-256 `30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35`.
  Таблица 160 уникальных ID имеет тот же SHA-256, что в [отчёте QA][table].
- [Сборщик][builder] берёт `frames[0].matrices[i]` именно из c05 при нулевом
  опускании. Это источник исходной стойки. Топология старых 337 кадров не переносится.
  Опорные `h_ref` и `θ_ref` берутся из r5 `squat_frames_v5d_r5.json` → `frames[0].pelvis`
  и `lumbopelvic_r5.json` → `rows.control_95_5[0].pelvis_pitch_deg`.
- Текущие `h(t)` и `θ(t)` дают [закреплённые ряды][manifest] производителя
  [52660aa][binding] и LP2 `rows.candidate`. По [формуле][formula] середина двух
  центров задаёт перенос, угол в градусах задаёт поворот вокруг Z.
  `Wᵢ(t) = T(h(t)) Rz(θ_ref − θ(t)) T(−h_ref) Wᵢ,c05`.
  [Слоты][frozen] сохраняются [при выпуске варианта B][b].
- Отпечатки SHA-256 вычисляются по ключам времени, затем по слотам 107, 127,
  128, затем по 16 коэффициентам в порядке столбцов. Числа IEEE 754 binary64
  little endian без заголовков, округления и нормализации.

| Вход или прогноз | SHA-256 |
| --- | --- |
| 3 исходные матрицы c05 | `a4845bb3d170341ac4d3a3cf0751fb63640116fff6eabeb7ca0806ecf0271a8d` |
| 1 713 прогнозов, `forwardSha256` | `ce2067020b875f848947c874e0b6832d35d4d14e43dfecffed89331479a496db` |
| 107 отдельно | `657dfa9807932f612c976c91fee208e531d49eaae6247415ca3c0277fa8d71bb` |
| 127 и 128 по отдельности | `008d2ca742d994f59acedf20ce6a1ca14cb964e82ed428991efc35b962d08ad4` |

Шесть синтетических тестов прошли, включая компенсацию неверной опоры,
при которой совпадают все позы и меняется отпечаток стойки. На реальных открытых
данных отдельный скалярный расчёт дал максимум 3,33 × 10⁻¹⁶ относительно прогноза.
Расчёты из Git и каталога совпали. [Ошибочные варианты QA][qa] проверены на
одной исходной стойке. Максимальный сдвиг начала экземпляра составил 102,563518 мм
при замене центра r5 первым центром par, 102,744233 мм при замене также наклона
и 554,529520 мм при повторном применении движения. Это искусственные подмены.

**Граница.** [Claude][claude] указал источник локальной точки бедра
`ct-hip.json → sides.r.centerM`, SHA-256
`99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc`.
`N19 = I` относится к системе донора. В `witness.py` эти данные не используются.
Сам перенос стойки не устанавливает родство. Ниже отдельно проверена регистрация
в исходном генераторе. Приёмка плеера и ENGINE остаётся у Lead и QA.

## Донорская регистрация до упаковки c05

**22.12.2026 · DONOR_ONLY.** [donor.py](donor.py) читает только локальные публичные Git-объекты.
`read_donor()` возвращает в памяти `(Donor, diagnostics)`. Матрицы NumPy действуют на столбцы,
расстояния в метрах. CLI выдаёт только агрегаты и имена звеньев. Кода чтения B здесь нет.
Нужны семь объектов из команды выше и следующие семь исходников опубликованной сборки.
При наличии объектов обе команды `git fetch` можно пропустить.

```sh
D=experiments/engine-01-a-c05-witness
git fetch --no-tags --no-write-fetch-head --no-recurse-submodules origin \
  a88327a5f35b842a85da965fc10cbfc29739636e b1197065725d637c0f22ea16a3428d5e6098ed10 \
  5340da57e39fb939b08fafeba86af2205f2d4530 e7ba047ef3eb1156ba4c7895b6058cb3a21398e9 \
  ba37ad9bb75b010f449e83b629d151f75909e026 562d474923f4fda61773e7ae42e991f55c50f20c \
  0f9949155f45655284edbd31d232cb93b840be0d
python3 -I -B "$D/test_donor.py" --public -q
python3 -I -B "$D/donor.py"  # 2 при DONOR_ONLY, 1 при отказе
node experiments/engine-01-a-root-pelvis/registration.mjs  # 2, BLOCKED
```

**Что установлено.** В [исходном риге][rig] `ground → sacrum → pelvis → femur_r` — путь
**тел**. [Крепление][weld] из `pelvis-block.json.surfaceFit` и [округление OpenSim][round]
воспроизводят позу таза. [Коррекция бедра][fix] сохраняет это крепление.
Риг [загружает][input] `sequences-head-neck.json`, выбирает именованную опору
`pronation` и использует её начальную позу. Это отдельный вход до генерации приседа.
Оси донора +X вперёд, +Y вверх, +Z вправо. Ни один ключ приседа не назначен нейтралью.
Сам `topology.json` имеет статус `topology-only`. У крепления `anatomicallyValidated=false`.

* [Источник][hip-src] и [регистрация][ct] в [изолированном тесте][hip-report] дают
  `P = sides.r.meshes.pelvis.restToWorld`,
  `c = sides.r.centerM`. [Исходный r5][archive-hip] применяет `inv(P) c` в локальном тазу.
  Исходный `points[hip_r]` отстоит от выбранного центра на 40,589 мм.
  В [r3][r3] и слоте 19 совпадают байты уже преобразованного бедра. Для этого буфера
  точка равна `c`, [N19 = I][claude] в системе донора. Применять ещё раз
  `meshes.femur.restToWorld` нельзя. Для 107/127/128 проверены все упорядоченные
  вершины против r3. Максимальное расстояние 0,00006922 мм без подгонки.
* [Расчёт стойки][stance-hip] использует `pelvis` и [полный кватернион][quat].
  В [архивной сборке][axial] 107 берётся из `fit.comparison` (soft-stance), а обе
  половины таза — из [двустороннего решения][closure]. Штатный
  `qa/build-ct-bilateral-axial-track.mjs` воспроизвёл [JSON стойки][stand] побайтно.
  [r5][r5-build] с `--spine-only` воспроизвёл `spine-flexed.json` с SHA-256
  `afe88bbcad49a35b915d9396503c205af2bfbd8412bfcbe1ef46d154f0497726`.
* Точка `L5_S1_IVDjnt` восстановлена [по поверхностям][surface] 107 и 106 с проверкой
  ID и хешей `axial-surface.json`. [Переход в стойку][point] даёт расхождение
  менее 5,21 × 10⁻¹⁵ мм с `lumbarFlexion.standingAnchorsM`. Это инженерная оценка,
  независимая от LP2. Для переноса используется её координата в крестце.
  Прокси S1 из LP2 годится для проверки знака, L1 движется относительно таза.

**Где теряется родительство.** В r5 после [выбора поясничной ветви][branch]
[`pelvisMove`][pelvis-move] переносит 107/127/128. [При объединении][merge] остаётся плоский
массив из 42 + 118 мировых матриц. Для этих трёх слотов после [поправки][lp-r5]
прямой расчёт `T(hR) Rz(−pitch) Ralign T(−hipArchive) Warchive` совпал с 1 011
матрицами c05 до 4,45 × 10⁻¹⁶. При нулевом опускании поворот по pitch равен нулю.

Дальше [c07s][builder] использует только стойку c05. Ветка [par][count] сохраняет
маршруты. Для 19 [производитель][lower] выдаёт `STANCE · W · Rf`, для таза
используются середина двух центров и `θref − θ`. В [LP2][gap] преобразование
`Wpelvis_sym · inv(P)` встречается в расчёте зазора. В seek2 [ROOT][frozen]
группирует другие слоты, `GridHelper` остаётся [объектом сцены][grid].

На 571 открытом ключе расстояние между `W128 inv(P) c` и `W19 c` достигает
0,00008663 мм. Разность вдоль Z объясняется изменением бокового смещения
правого центра от середины относительно r5. Остаток в 3D до 2,84 × 10⁻¹³ мм.
Сохранять полную матрицу и перенос. Контроль с обратным знаком даёт сдвиг
`L5_S1_IVDjnt` на 91,26 мм на ключе 205 и 90,08 мм на удержании. На девяти
архивных позах зеркальная подмена 3D поворота сохраняет центр и сдвигает
начало CT-системы бедра до 3,23 мм. Кватернион извлечён из тех же строк.
Это проверка чувствительности. Допуски к анатомии здесь не устанавливаются.

**Передача Lead.** Место экспорта у владельца сборки — до строки 119 [упаковщика][merge].
Сохранить `rigReference`, позы тел, крепления экземпляров и преобразование в стойку
с указанием источников и единиц. Для точной версии seek2 нужен явный выбор общей нейтрали и
корня с источником движения, отображение тел в полные ID 107/127/128/19
с креплениями и родителем 19. Если используется сокращённое дерево, сохранить
преобразования пропущенных тел. Привязать запись к хешам таблицы, буферов,
шкалы времени и входов. Задать по одному источнику движения. Два экземпляра
`pelvis` не позволяют выбрать 128 по матрицам. Для отдельной анатомической
привязки [штатный экспорт][markers] сохраняет систему опоры, поверхность и точки.
В этой сборке их утверждение отсутствует. [QA][qa-world] проверила мировой
перенос. Здесь зарегистрированный FK на B и сравнение с B остаются на нуле.

<a id="ct-hip"></a>

## Правый CT-центр в двух локальных системах

**CT_SOURCE_ONLY.** [hip_source.py](hip_source.py) даёт Lead обе точки до чтения рядов приседа.
Вызов `read_right_hip()` возвращает `RightHip` в памяти. Столбцы однородных координат,
метры, +X вперёд, +Y вверх, +Z вправо. Положение тел задано именованной опорой
`pronation` из CT-отчёта. CLI выдаёт только агрегаты и идентификаторы.

Из корня этой ветки при наличии локальных объектов выполните

```sh
D=experiments/engine-01-a-c05-witness
python3 -I -B "$D/hip_source.py" --public
python3 -I -B "$D/test_hip_source.py" --public -q
```

Код 0 означает успешную проверку публичных входов. При нарушении источника CLI даёт код 1.
Для автономного запуска нужны семь объектов [первой проверки](#порядок-действий-для-qa-и-lead),
три файла `unified-rig` из checkout (`topology.json`, `sequences-head-neck.json`, `pelvis-block.json`)
и пять объектов ниже. Если последних нет, в разрешённом checkout их можно получить отдельно.

```sh
git fetch --no-tags --no-write-fetch-head --no-recurse-submodules origin \
  54b1649a6cde64f45999e1e19e439810a898afbc a88327a5f35b842a85da965fc10cbfc29739636e \
  e7ba047ef3eb1156ba4c7895b6058cb3a21398e9 5340da57e39fb939b08fafeba86af2205f2d4530 \
  0f9949155f45655284edbd31d232cb93b840be0d
```

### Источник точек

1. [Профиль генератора][profile] `hipCenterProfile.r` совпал с `sides.r.referenceCenterM`.
   [Изолированная проверка][isolated] переносит точку движением тела таза и записывает
   `c = sides.r.centerM` в системе донора. SHA-256 исходного `ct-hip.json`
   `99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc` совпал с [записью][hip-src],
   двусторонним отчётом и c05. Нативная точка `hip_r` отстоит на 40,588873 мм.
2. `P` и `F` задают тела `pelvis` и `femur_r` в той же системе. Их [прямые преобразования][ct-body]
   сверены с `sides.r.meshes.{pelvis,femur}.restToWorld`. Обе стороны связи заданы до приседа.
   `pelvis_local = solve(P,c)`, `femur_r_local = solve(F,c)`. Сохранена точность исходных матриц.
   На всех 126 позах изолированной проверки расхождение перенесённых точек ≤ 2,65 × 10⁻¹⁴ мм.
   Ось этого диагностического перебора применяется только в нём.
3. Для уже [перенесённого в систему донора][bake] буфера `femur-r` действует
   `baked_femur_local = c`. [Сборка симметричного донора][sym-copy] копирует отчёт,
   [нижний производитель][ct-leg] использует правый центр при полном повороте бедра.
   Хеш исходных локальных вершин `8f6d38fc…` совпал в CT-отчёте и `bilateral-surface.json`.
   У c05 проверены байты уже преобразованного буфера `8b9067fa…`. Первичную сетку заново не загружали
   и побайтовое воспроизведение её преобразования не заявляем. Повторное применение `F` к `c` ошибочно.

### Проверка движения по источникам

Пусть `B₀` — явная `pelvisMatrix` [замкнутой двусторонней пробы][closure] с нулевым
`ankleAdvanceDeg`. Обе половины используют `B₀ P`. Положение тела берётся до разбиения на меши.
Преобразование в стойку [r5][r5-build] равно `U = T(hR_ref) A T(−B₀ c)`, где `A` выравнивает
нормаль симметрии с +Z. Общий сдвиг выравнивания сокращается при вычитании центра.
[Сборщик][builder] явно задаёт `h_ref` и `θ_ref` по двум рядам r5. Эти данные используются
только как параметры переноса. Нейтраль из первой позы приседа не выбирается.

Для каждого из 571 ключа `h` — середина правого и левого центров [нижнего ряда][lower],
`R = Rz(θ_ref − θ_LP2)`, `D = T(h) R T(−h_ref)`. Отсюда исходная поза тела таза
`P(t) = D U B₀ P`. Путь через [полное крепление][weld] даёт `D U S H` для опорной позы
крестца `S` и неокруглённого `H`. Для проверки используются две заранее определённые разности.

- Изменение бокового смещения центра `δ = (hR − h) − R(hR_ref − h_ref)` известно из полей
  производителя. Максимум 0,000086631 мм.
- Разность путей в CT-точке `ε = D U (S H − B₀ P) pelvis_local` учитывает сериализацию поз
  и двустороннее решение. Максимум 0,000189961 мм. Для пути через крепление ожидаемое
  расхождение с центром на бедре равно `δ − ε`, максимум 0,000208525 мм.
  Необъяснённая часть за цикл меньше 2,79 × 10⁻¹³ мм.

В `place_baked` входит **внешний полный поворот 3×3** из `bones_right.femur`.
Перенос этой матрицы используется только при сравнении. На обеих ветвях его можно воспроизвести
по двум CT-точкам и указанным разностям. Максимум по коэффициентам 3,34 × 10⁻¹⁶.
Это проверка переноса при заданной ориентации. Самостоятельное вычисление ориентации и
зарегистрированный FK остаются открыты. Строки поз c05 читаются для сверки после предсказания.
Никакая из этих разностей не применена к плееру.

[Девять проверок](test_hip_source.py) прошли также без remote в локальной базе с 15 объектами,
Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0 и Node 24.22.3. Вызваны исходные
[`ctV5dR4ArchivedHip`][archive-hip] и [`hipMotion`][quat]. Отдельный перевод внешней ориентации
в кватернион даёт расхождение коэффициента до 9,27 × 10⁻¹². Разворот знака наклона оставляет
центр практически на месте и смещает начало системы таза до 47,65 мм. Зеркальный знак
относительного вращения аналогично смещает начало системы бедра до 12,57 мм.
Это контрольные подмены. Проверены также сторона, хеш буфера, порядок, единицы, подстановка
нативной точки, повторное преобразование и сдвиг только проверяемой цели на 10 мм.

**Остаётся за Lead и владельцем сборки.** До [упаковки][merge] явно связать тело таза
с экземплярами и правым бедром по версии и полным ID, определить корень и общую нейтраль,
источник ориентации и порядок переноса. Для этой проверки [Claude добавил экспорт][factors-export]
факторов `STANCE`, `W(t)` и `s['Rf']` до записи мировой матрицы.
QA отдельно сверяет их происхождение и результат на разрешённой B. В этом тесте прочитаны
571 ключ, включая нижнюю позу и возврат. Метка удержания проверена, промежуточных поз 0.
Оригинальная B, зарегистрированный FK и анатомическая приёмка здесь не проверялись.
`root`, `N128`, `parent19` остаются `UNKNOWN`.

<a id="femur-factors"></a>

## 22.12.2026 · независимый поворот правого бедра и перенос CT

[Офлайн-вход QA](hip_factors.py) связывает поворот 19 из [экспортёра Claude][factors-export]
с [расчётом CT-точки](#ct-hip). Обычный плеер B не изменён. Выход содержит только
счётчики, идентификаторы и максимальные остатки. Режим измерений, без приёмки.

### Запуск

Из корня этой ветки можно проверить синтетику и отдельно наличие публичных зависимостей.

```sh
D=experiments/engine-01-a-c05-witness
python3 -I -B "$D/hip_factors.py" --synthetic
python3 -I -B "$D/test_hip_factors.py" --public -q
```

Для первой команды достаточно Python, NumPy, SciPy и исходников этой ветки.
Для второй и для проверки реальных факторов нужны 14 локальных Git-объектов из
[проверки CT](#ct-hip). Это шесть объектов нижнего ряда, LP2, r5 и метаданных,
три объекта unified-rig и пять объектов CT. Архив c05 с идентификатором
`bdb796e4…` здесь не требуется. Чтение через `git --no-lazy-fetch --no-replace-objects`.
Вторая команда проверяет часы, публичный перенос CT и идентичность целевого ряда
отдельно. Она не проверяет ориентацию на реальных факторах.

**Только на уже разрешённой машине QA.** `FACTORS` указывает на исходный локальный
файл автора, `SEEK2_ZIP` — на имеющийся оригинал. Для первой команды ZIP не нужен.
Вторая дополнительно сверяет те же предсказания с действительной записью 19.
Синтетический режим нельзя смешивать с этими входами.

```sh
python3 -I -B "$D/hip_factors.py" --factors "$FACTORS"
python3 -I -B "$D/hip_factors.py" --factors "$FACTORS" --seek2 "$SEEK2_ZIP"
```

При отказе CLI выдаёт `REJECTED` и код 1 без путей и входных чисел. Код 0 и
`MEASURED` относятся только к указанному `scope`. Для реальной сверки с B нужны
`BKeys=571` и раздел `seek2`. В поле `lower` приведена отдельная сверка
с [нижним производителем][lower]. Закрытые файлы остаются у QA.

### Происхождение и порядок вычислений

1. В [заявлении автора][factors-author] связан экспортёр
   `70f84f66a1ab79bb85091dcb34fa7ecf11e89fe6` (blob `3ed6a57e8acae9a6f5f1d3caebd4bb2ee0b8553f`)
   с файлом `claude-producer-factors/1`. Ожидаемый SHA-256 исходных байтов
   `7a9a2698406b9abe0274a46c4dd9bfa711efb93bee200932bcd70d9c95fb3df0`.
   Проверка идёт до разбора JSON. В файле нет собственных меток времени, единиц,
   стороны и git-ревизии. Их задают точный отпечаток автора, схема производителя,
   [источники][manifest] и [привязка][binding] seek2. Другой экспорт требует
   отдельного подтверждения источника. Переопределения отпечатка из CLI нет.
2. Из LP2 независимо восстанавливаются часы с направлением и высотой.
   SHA-256 шкалы `3bcaf59fc7f451f3f619cc6b0ae63206cbe5a7e70a118cc2fa94815bbc6b6fa9`.
   Проверяются 286 пар и все 571 значения карты `0…285…0`. Нижний ключ имеет
   `t=2`, `holdUntil=2.5`, возврат происходит в 4,5 с. Метка удержания не создаёт
   новой пробы.
3. Факторы заданы строками 4×4, действуют на столбцы, мир в метрах, +X вперёд,
   +Y вверх, +Z вправо. `restore` вычисляет и фиксирует только 3×3 блоки
   `R(STANCE) @ R(W[k]) @ R(Rf[k])` для всех времён до чтения нижнего ряда.
   [W][factors-w] задаётся опорой переднего отдела стопы, [Rf][factors-knee] —
   [коленный множитель][factors-anatomy]. Место локального поворота бедра в
   зарегистрированном дереве остаётся открытым.
4. Для переноса `_centres` извлекает лишь две записи центров из каждого кадра
   точного нижнего blob. Матрицы сравнения находятся в тех же байтах и разбираются
   только после расчёта. `pelvis_transport` использует исходную опору r5, LP2
   и двустороннее решение для тела `pelvis`. Базис проверяется отдельно, поскольку
   вращение родителя вокруг верной точки сохраняет её положение.
   `place_baked` сохраняет уже мировой
   поворот и определяет перенос из CT-точек и бокового смещения. Переносы из
   факторов в эту операцию не передаются. Слот 128 родителем не назначается.
5. Сверка читает `bones_right.femur` по столбцам, затем при запросе проверяет
   точный ZIP и скрипт B, происхождение, полную таблицу, часы и идентичность
   `19 / femur-r / femur / mirrorZ=false`. Поворот и перенос сравниваются
   отдельно. Применяются численные проверки существующего CT-входа и
   [проверки автора][factors-check]. Клинических порогов нет.

**Фактический охват.** На [независимой синтетике](synthetic_hip.py) эталон построен
произведением кватернионов и действием на точку. На 571 ключе проверены 5 139
коэффициентов поворота, максимум разницы 5,56 × 10⁻¹⁶. Расхождение начала системы
после переноса CT до 1,70 × 10⁻¹³ мм. [Тесты](test_hip_factors.py) включают
перестановку факторов, повторное применение таза, подгонку только по стойке,
подмену стороны при равных позах, изменение часов и контроль порядка чтения.
В изолированной базе без remote с 14 публичными объектами прошли 13 проверок.
Для реального переноса центра до сравнения ориентации остаток до 1,12 × 10⁻¹⁶ м.
Закрытые факторы и B здесь не читались. Реальных сравнений ориентации 0,
промежуточных вычислений 0, зарегистрированный FK 0.
`root`, `N128`, `parent19` и анатомическая система остаются `UNKNOWN`.

[factors-export]: https://github.com/AlexBorovinskiy/home-workouts/blob/70f84f66a1ab79bb85091dcb34fa7ecf11e89fe6/experiments/ankle-recalibration/analysis/export_frames.py#L39-L85
[factors-check]: https://github.com/AlexBorovinskiy/home-workouts/blob/70f84f66a1ab79bb85091dcb34fa7ecf11e89fe6/experiments/ankle-recalibration/analysis/verify_factors.py#L11-L25
[factors-w]: https://github.com/AlexBorovinskiy/home-workouts/blob/70f84f66a1ab79bb85091dcb34fa7ecf11e89fe6/experiments/ankle-recalibration/analysis/chain3.py#L92-L94
[factors-knee]: https://github.com/AlexBorovinskiy/home-workouts/blob/70f84f66a1ab79bb85091dcb34fa7ecf11e89fe6/experiments/ankle-recalibration/analysis/squat_sym.py#L40-L45
[factors-author]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7934728471
[factors-anatomy]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7935350856

[profile]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/ankle-qa-ct.html#L1131
[isolated]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/qa/ct-hip-audit.mjs#L13-L56
[ct-body]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/ankle-qa-ct.html#L105-L109
[bake]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/tools/fetch_vhm_world.py#L27-L49
[sym-copy]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/build_sym.py#L60-L61
[ct-leg]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/squat_sym.py#L19-L45
[pelvis-move]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-v5d-r4-spine.mjs#L96-L132
[rig]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/ankle-qa-ct.html#L1285-L1294
[weld]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/fit_pelvis_block.py#L45-L55
[round]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/sample_sequences.py#L15-L20
[fix]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/restore_neutral_stance.py#L51-L63
[input]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/ankle-qa-ct.html#L2212
[hip-src]: https://github.com/AlexBorovinskiy/home-workouts/blob/169b76f07659ab42af49269371012bfa35414e73/source.json#L2-L5
[ct]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/unified-rig/ankle-qa-ct.html#L1175-L1194
[archive-hip]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-v5d-r4-spine.mjs#L50-L62
[r3]: https://github.com/AlexBorovinskiy/home-workouts/blob/78598b10cf9cf6ca6dcac7c84fae451570a61d7b/experiments/ankle-recalibration/replay/export.py#L54-L79
[stance-hip]: https://github.com/AlexBorovinskiy/home-workouts/blob/525d817fe9785ebff98dcfebfcce4da46b2842eb/qa/squat-reserve-audit.js#L271-L288
[quat]: https://github.com/AlexBorovinskiy/home-workouts/blob/525d817fe9785ebff98dcfebfcce4da46b2842eb/qa/ct-pelvis-motion.mjs#L38-L56
[axial]: https://github.com/AlexBorovinskiy/home-workouts/blob/166e1f5877b140d739d8130f31cf493c99ef2b72/qa/ct-bilateral-axial-track.mjs#L50-L86
[closure]: https://github.com/AlexBorovinskiy/home-workouts/blob/148e0d1bd6dbb2aaa94b28b77461c85a7eab19bb/qa/ct-bilateral-articulation.mjs#L65-L97
[stand]: https://github.com/AlexBorovinskiy/home-workouts/blob/6309a8e16901ff50dd711ded0eb6657ea7ecd2bf/README.md#L3-L11
[r5-build]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/build-squat-mvp.mjs#L9-L79
[surface]: https://github.com/AlexBorovinskiy/home-workouts/blob/f8d9cd80f2c02fc5b5e5d49de425c3c06c47f8cc/unified-rig/ankle-qa-ct.html#L1059-L1068
[point]: https://github.com/AlexBorovinskiy/home-workouts/blob/f8d9cd80f2c02fc5b5e5d49de425c3c06c47f8cc/qa/squat-reserve-audit.js#L22-L38
[branch]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-bilateral-lumbar-flex.mjs#L9-L33
[merge]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/build-squat-mvp.mjs#L104-L135
[lp-r5]: https://github.com/AlexBorovinskiy/home-workouts/blob/d26eef6278f7f733d814ddcf9f767ed4de9814e0/qa/apply-squat-mvp-lumbopelvic.mjs#L97-L134
[count]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L68-L85
[lower]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/export_frames.py#L40-L56
[gap]: https://github.com/AlexBorovinskiy/home-workouts/blob/11dbf0775f897bb01ce171909bed1a906b8f1b26/experiments/ankle-recalibration/analysis/lumbopelvic.py#L135-L155
[grid]: https://github.com/AlexBorovinskiy/home-workouts/blob/d5a19feb72f16b2133aa8782de222d04029f8efd/experiments/engine-01-a-offline-player/player.mjs#L184-L190
[markers]: https://github.com/AlexBorovinskiy/home-workouts/blob/c5c5f33f44a49b0f4074430567f3eb07a7c091bf/qa/ct-pelvis-landmark-picker.mjs#L415-L428
[qa-world]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7923680035
[hip-report]: https://github.com/AlexBorovinskiy/home-workouts/blob/a24e0cfdddbe4b581c241d97d99b0bb50bea3572/qa/ct-hip-audit.mjs#L45-L55

[c05]: https://github.com/AlexBorovinskiy/home-workouts/tree/3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c/frontal-chain-c05
[pin]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/build.py#L29-L34
[member]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/phase_inputs.py#L187-L204
[builder]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L39-L79
[formula]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07/build.py#L33-L43
[routes]: https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L92-L123
[manifest]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_sources.json
[binding]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_binding.json
[frozen]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L76-L79
[b]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_coupled.py#L80-L106
[table]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7895676448
[claude]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7921897106
[qa]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7922235970

# ENGINE-01 · Какие входы seek2 B можно сверить до переноса

> **Обновление 20.12.2026.** После [аудита регистрации](REGISTRATION.md)
> производитель уточнил нейтраль и связь для пары 19 → 0.
> [Задача QA](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7896693536)
> ограничена этой парой. Остальные вопросы регистрации остаются открытыми.

## QA · Правая пара 19 → 0

**Подготовлен [pair.py](pair.py). Прогон на B не выполнялся.** В
[ответе производителя][pair-author] на [запрос о регистрации][pair-request]
подтверждены `parentId(tibia-r) = femur-r`, `N₁₉ = I`, `N₀ = J.A0[0]`
в координатах донора. Ответ от 20.12.2026 23:22:20 UTC, SHA-256 строки
`body` из GitHub API в UTF-8 без нормализации
`2c3c91422dd85e03f4c785415c42e9ac2664cf2d9b2c0851f87cd021402882c2`.

[QA подтвердила тождество 42 рядов][pair-qa]. В этой проверке мировая матрица
бедра на каждом ключе задаётся извне слотом 19 точного B. Это граница расчёта
двух звеньев. Родитель бедра, нейтраль таза 128 и корень модели B остаются
`UNKNOWN`. [Относительное движение таза и крестца][pair-pelvis] допускает
произвольное постоянное смещение локальной системы. [Маршрут KB][pair-kb]
сохраняет эту границу.

### Запуск в уже разрешённой среде

Из корня данной ветки нужны Python 3.10+, NumPy и Node.js с поддержкой
`--input-type=module`. Используйте существующие проверенные локальные входы.
Скрипт не обращается к сети, не распаковывает файлы на диск и не запускает
код из входных деревьев или архива. Достаточно исходных байтов перечисленных
файлов с сохранением путей. Папки с данными остаются за пределами репозитория.

| Аргумент | Обязательный источник |
| --- | --- |
| `G` | `52660aa992b9c9d488b968d9b26e6b4e219cdadf`. В `experiments/ankle-recalibration` нужны 16 исходников из `CODE` и `results/squat_frames_glideBs3par.json` (blob `643b9b0ca99fe01cfcf00577054637bb0aa9ea2f`). |
| `D` | [seek2][pair-seek] `6cce7c4bc7c740054083758b78b2b685918fd142`. В `shoulder/` нужны `par_sources.json`, `par_binding.json`, `par_coupled.py`, `par_seek_camera.py`, `par_seek_batch.py`. |
| `ATLAS_TRACK` | Исходный `ct-ankle-atlas-track.json` из `89238d8e1c87b0c94fe23db3c7b277b44e0b4265`. [Манифест атласа][pair-atlas] задаёт `trackSha256` и `positionsSha256` правой большеберцовой. |
| `DATA_SYM` | Каталог производителя с `atlas-data.json`, `tibia_r.npy`, `ct-knee.json`. Для последнего нужен `reportSha256` из [манифеста колена][pair-knee] `cb860438a6498595b1bd66e86429b87ef08df60e`. |
| `SEEK2` | Оригинальный ZIP seek2, 56 131 164 байта, SHA-256 `989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222`. Проверяются 25 уникальных членов, CRC, SHA-256 B, его схема, привязка к производителю, таблица экземпляров и шкала ключей. |

```sh
set -eu
umask 077
python3 -I -B experiments/engine-01-b-replay-preflight/pair.py \
  "$G" "$D" "$ATLAS_TRACK" "$DATA_SYM" "$SEEK2"
```

### Откуда берутся нейтраль и поворот

1. [Исходный атлас][pair-atlas-build] сохраняет порядок костей. [Подготовка][pair-prepare]
   и [построение data_sym][pair-sym] сохраняют правую сторону. Весь объект
   `sides.r` после удаления встроенных буферов должен совпасть с эталонным треком.
   По [atlas_frame][pair-common] → [Joint.A0][pair-joint] → [Leg.A0][pair-leg]
   выбирается `matrices[0]` единственного кадра **нулевого угла атласа**
   в `motions.ankle.frames`. Ключ 0 приседа в этом выборе не участвует.
2. Правые `kc, ka` берутся из `sides.r.centerM` и `sides.r.axis` отчёта колена.
   Для `TAX` сверяются порядок, тип и хеш исходных байтов `tibia_r.npy`.
   [Код производителя][pair-tax] использует разность средних точек верхней
   и нижней полос по 30 мм вдоль локальной Y. В [tib_dir][pair-tib] передаётся
   единичное преобразование. Дополнительного поворота оси через A0 нет.
3. [Экспортёр][pair-angles] сохраняет оба угла в градусах из той же строки
   расчёта. [state2][pair-state] задаёт порядок активных вращений, а
   [world3][pair-world] — общее преобразование `W` до применения `STANCE`.
   Значения `Δ₀` для всех 571 ключей рассчитываются до открытия B. В мировых матрицах
   используются метры, оси +X вперёд, +Y вверх, +Z вправо, запись по столбцам.

```text
Rf(t)  = rot(TAX, kc, tibial_rotation_deg) · rot(ka, kc, −knee_flex_deg)
W₁₉(t) = STANCE · W(t) · Rf(t)       W₀(t) = STANCE · W(t) · A0[0]
B₀     = inv(N₁₉) · N₀ = A0[0]      Δ₀(t) = inv(Rf(t))
Ŵ₀(t)  = Ŵ₁₉(t) · Δ₀(t) · B₀
```

[Закреплённый ENGINE][pair-engine] `63a1954bfad0e5ec25b329adfa90b109fb534c81` получает
две матрицы через `bindRig` и по одному источнику на звено через
`composeMatrixPose`. Исходный слот 0 служит только эталоном сравнения.
Извлечение `Δ₀` из тех же двух мировых матриц проверило бы лишь обратимость
формата и API. Такого резервного режима здесь нет. Проверка зависит от
исходных углов и измеренного положения бедра. Физика, полный FK, интерполяция,
плеер и приёмка поставки A остаются за её пределами.

### Результат и границы проверки

При ошибке входа или расчёта скрипт возвращает код 2, `BLOCKED` и `residuals: null`.
Код 0 с `MEASURED` означает получение чисел, `verdict` остаётся `null`.
Передайте только идентификаторы версий и прогона, количество ключей и агрегаты.
В `anchor` проверяется сохранение внешнего положения бедра, в `prediction` —
ошибка предсказанной позы голени. Для каждого звена `maxAbs` — максимум
по 571 × 16 коэффициентам, `maxTranslationM` — максимальная евклидова
ошибка переноса в метрах. Оба индекса соответствуют первому ключу максимума,
нумерация с нуля. Сохраняется исходный ключ удержания 285 с 2 до 2,5 с.
Критерий приёмки определяет Lead.

В Cloud проверены синтаксис Python и JavaScript, импорт исходного ENGINE,
21 открытый файл `G` и `D` и отказы при 21 поочерёдной подмене файла.
При отсутствии ряда ног запуск остановился до чтения регистрации как в обычном
режиме, так и с `-O`. Также отклонены отсутствующий и изменённый `check.py`,
изменённые ядро и библиотека, посторонний открытый файл вместо трека или ZIP.
Использованы Python 3.12.14 и Node.js 24.22.3. Без приватных входов позы
не рассчитывались.

Для независимой сверки QA может взять начало и концы трёх единичных осей
локальной системы голени и перенести их через `A0[0]` в систему донора.
Затем вокруг `kc` применить поворот на `−tibial_rotation_deg` по `TAX`,
следом на `+knee_flex_deg` по `ka`, после чего перенести точки через
исходную позу бедра. Разности с преобразованным началом дают столбцы
ориентации. Сопоставить остатки на тех же ключах, оставив координаты
в разрешённой среде.

[pair-author]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7896611407
[pair-request]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7896011574
[pair-qa]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7895676448
[pair-pelvis]: https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7896581268
[pair-kb]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cf140ebeb224137b9eea9fd35cc1a69cd11af19/knowledge/ROUTING.md#L6
[pair-seek]: https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_seek_batch.py#L41-L55
[pair-atlas]: https://github.com/AlexBorovinskiy/home-workouts/blob/89238d8e1c87b0c94fe23db3c7b277b44e0b4265/source.json
[pair-knee]: https://github.com/AlexBorovinskiy/home-workouts/blob/cb860438a6498595b1bd66e86429b87ef08df60e/source.json
[pair-atlas-build]: https://github.com/AlexBorovinskiy/home-workouts/blob/a95cfbb52624b94b3d7b365146665fa5660944e3/qa/build-ct-ankle-atlas.mjs#L32-L66
[pair-prepare]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/prepare_data.py#L4-L11
[pair-sym]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/build_sym.py#L14-L61
[pair-common]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/common.py#L4-L14
[pair-joint]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/sweep.py#L4-L10
[pair-leg]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/stance.py#L19-L23
[pair-tax]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/clinical.py#L4-L10
[pair-tib]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/stance.py#L40-L42
[pair-angles]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/export_frames.py#L39-L56
[pair-state]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/squat_sym.py#L19-L45
[pair-world]: https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/chain3.py#L92-L94
[pair-engine]: https://github.com/AlexBorovinskiy/home-workouts/blob/63a1954bfad0e5ec25b329adfa90b109fb534c81/motion-core/kinematics.mjs#L20-L124

## Первоначальная проверка открытых рядов

Далее сохранены результаты и команды первоначального прогона `e396eb7`.
Сверка нижних слотов [уже выполнена QA][pair-qa]. Повторять её не требуется.

**Измерены только открытые строки производителя.** На трёх исходных рядах
воспроизведён хеш шкалы времени. Для двух правых костей получены независимые
от упаковки хеши числовых рядов. Само воспроизведение B остановлено до входа
в ядро. Остатки `source ↔ ENGINE` неизвестны (`null`). Число сравнений с B равно нулю.

[Задача](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7894892356) · [План §§04–06, 10](https://github.com/AlexBorovinskiy/home-workouts/blob/749e2b8a073a6e6d46a46cbbd650aef2aaf48980/MASTER_PLAN_RU.md) ·
[Маршрут Архивариуса](https://github.com/AlexBorovinskiy/home-workouts/blob/c7abc0a4954993c37e95d76ee9c6c3b1d96aec18/knowledge/ROUTING.md#L6) ·
[Границы предыдущей проверки QA](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7894743703)

## Повторить без архива

Из корня этой ветки запустите Python 3.10+ со стандартной библиотекой.
`G` и `D` указывают на два разрешённых дерева **исходников**. Подойдут и
отдельные выгрузки перечисленных файлов с сохранением путей и исходных байтов.
Для полных рабочих копий сначала сверьте ревизии.

```sh
set -eu
test "$(git -C "$G" rev-parse HEAD)" = 52660aa992b9c9d488b968d9b26e6b4e219cdadf
test "$(git -C "$D" rev-parse HEAD)" = 6cce7c4bc7c740054083758b78b2b685918fd142
python3 -I -B experiments/engine-01-b-replay-preflight/check.py "$G" "$D"
```

Скрипт читает только 16 файлов. В `G` это генератор и три таблицы,
в `D` два манифеста и десять файлов кода из `ROUTE`. Он сверяет их байты до
разбора, не импортирует проверяемые программы, не обращается к сети и ничего
не записывает. Совпадение файлов не доказывает текущий HEAD рабочей копии.
Код 0 означает только `PUBLIC_PRODUCER_ONLY`. При ошибке входа код 2,
без частичных хешей движения.

Отдельно выполнена [штатная проверка источников](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/PAR_PREFLIGHT.md#L5-L15)
на CPython 3.12.14 и NumPy 2.3.5. В изолированной копии без remote восстановлены
по ответам GitHub только нужные открытые объекты Git. Сверены исходные ID
коммитов, деревьев по пути к таблицам и самих blob. Для повторения этой
команды в `D` нужны локальные объекты `a2c8f24` и `11dbf07` из таблицы ниже.

```sh
export GIT_NO_LAZY_FETCH=1
python3 -I -B "$D/shoulder/par_preflight.py" sources "$D/shoulder/par_sources.json" \
  6f190670abebb3924b45c50bcdf80c65ddd3209066cdfa3336ca18351cf028aa
```

Неизменённый `par_preflight.py` вернул `SOURCES_ONLY`. Отдельный вызов
[`par_base.select()`](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L41-L58)
вернул ту же шкалу и те же хеши двух костей при расчёте по `tracks[0]`.
Сборщик архива и `bundle` не запускались.

### Полученные числа

По 571 строке из `frames`, `rows[schedule=arms_forward_ramp]` и
`rows.candidate`. Для каждого индекса совпали время, направление, глубина
и конец удержания. Проверены все 285 пар обратного хода. Направление берётся
из `direction`, внутреннее поле `phase` нижнего решателя имеет другой смысл.
Индексы с нуля. Ключ 0 при 0 с, 285 при 2 с, единственное `holdUntil=2.5`,
286 при 2.569803196086258 с, 570 при 4.5 с. Дополнительного ключа в 2.5 с нет.

| Что хешируется | SHA-256 |
| --- | --- |
| Шкала `t,phase,pelvisDropMm[,holdUntil]` в порядке [integrate.encode](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L87-L92) | `3bcaf59fc7f451f3f619cc6b0ae63206cbe5a7e70a118cc2fa94815bbc6b6fa9` |
| `frames[*].bones_right.femur` | `eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513` |
| `frames[*].bones_right.tibia` | `c4aa34b2480cb550538902c25ab61e72b43558338187ed3a7ecc54c6a5c688d7` |

Для каждой кости отдельно последовательно хешируются 571 × 16 значений
в порядке записи по столбцам, `struct.pack("<16d", *values)` на ключ,
всего 73 088 байт без заголовков. Это двоичные числа IEEE 754, включая знак нуля.
Мировая система в метрах, X вперёд, Y вверх, Z вправо. Без округления,
транспонирования, отражения или нормализации. Хеши служат для сверки **одного
представления** и отличаются по назначению от SHA-256 файла B.

Оба хеша костей совпали с независимым расчётом на Node.js 24.22.3 через
`Buffer.writeDoubleLE`. В 16 проверках каждый вход по очереди заменяли
другим подлинным файлом того же расширения. Все подмены и три варианта
неверных корневых каталогов отклонены.
Штатный режим и `-O` вернули одинаковый JSON. SHA-256 скрипта с LF
`1e5a418eed2f7c53b5243f2ae60405f2f3d01b106e4dc928facb3023519aa15f`.

## Откуда берутся строки

[par_sources.json](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_sources.json) имеет SHA-256
`6f190670abebb3924b45c50bcdf80c65ddd3209066cdfa3336ca18351cf028aa`.
Для каждой строки таблицы проверены одинаковые байты при первом указанном
коммите, в общем снимке `11dbf0775f897bb01ce171909bed1a906b8f1b26`
и в [генераторе](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L34-L44).
Имена приведены относительно `experiments/ankle-recalibration/results/`.

| Файл | Коммит входа | Git blob |
| --- | --- | --- |
| `squat_frames_glideBs3par.json` | `a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661` | `643b9b0ca99fe01cfcf00577054637bb0aa9ea2f` |
| `trunk_arms_glideBs3par.json` | `a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661` | `183cf8ec791235d2ee717efc020c150ad0237bbd` |
| `lumbopelvic_glideBs3par_lp2.json` | `11dbf0775f897bb01ce171909bed1a906b8f1b26` | `25e3f991596a0315fa88af70d2e71460b161cb2f` |

1. [База](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L92-L124) собирается на
   `368d3b457df0e29b4f6a1fcdadd59a3671d813f2`.
   [Экспортёр](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L44-L82) копирует в слоты 0–41
   нижние матрицы по таблице экземпляров. Для неизвестной геометрии у него
   есть подстановка `forefoot`. Поэтому для двух проверяемых костей отдельно
   нужны точные ID и ключи `geometry`. У таза иной путь. Для него требуются
   исходная мировая регистрация c05, опорная середина бёдер и наклон таза из
   `control_95_5[0]`, затем текущая середина бёдер и наклон из LP2.
   [Входы регистрации](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/build.py#L29-L35) закреплены
   отдельно. По центрам и углам из открытых трёх рядов матрицу таза не получить.
2. [Генератор](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L218-L261)
   на `52660aa992b9c9d488b968d9b26e6b4e219cdadf`, blob `e8690a9a837400cd2a8ccc78034844ccbd6e1e18`,
   профиль `par`, gain 1.0, выдаёт отдельный закрытый `shoulder01.coupled/1`,
   `kind=sensitivity`. Нужны также исходная A, данные регистрации и зависимости
   расчёта. Ряд содержит мировые изменения верхней части тела. Это промежуточный
   вход в упаковку. [Привязка](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_binding.json) имеет
   SHA-256 `897820ba198dac3e96e984b623cc9ff719bbdbe1b5c2e9329745bb4f10acc4e9`.
3. [Упаковка](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_coupled.py#L80-L121) один раз применяет
   `D_world × W_A` к 115 слотам. Остальные 45 — [0–41, 107, 127, 128](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/phase_inputs.py#L21-L26)
   — копируются из A через [FROZEN](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L70-L81).
   [seek1](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_seek_camera.py#L31-L44) и
   [seek2](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_seek_batch.py#L41-L55) сверяют уже
   существующие дорожки. Меняются только код камеры/отрисовки и поле хеша
   плеера в отчёте. Это прослеженный по коду маршрут. Байты частных выходов
   в этом запуске не проверялись.

| Контрольные входы по [передаче](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/PAR_COUPLED.md#L7-L21) и [seek2](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/PAR_SEEK_BATCH.md#L17-L27) | Требуемый SHA-256 |
| --- | --- |
| A · `replay-data.js` | `d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662` |
| Промежуточный JSON, 2 191 786 байт | `6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a` |
| seek2 ZIP, 56 131 164 байта | `989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222` |
| B · `shoulder-replay.js` | `69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae` |

## Где остановились и как продолжить

В проверенных открытых деревьях `D` и `G` готового B нет. Есть
[передача оригинала для уполномоченной среды](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7866770203).
Здесь архива не запрашивали. Для чтения уже готового B промежуточный JSON
и пересборка не нужны.

| Экземпляр | Свидетельство о слоте B | Что ещё установить |
| --- | --- | --- |
| Таз справа | 128 по [проверке исходника](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7884772191), отдельно от 127 и крестца 107 | Полный `meshes[128].id`, корень, нейтраль и все исходные мировые позы |
| Бедренная кость справа | 19, `femur-r` по [проверке импортёра](https://github.com/AlexBorovinskiy/home-workouts/blob/c9af1f2404dee1e8ba4f034b20b8d48bb908e9a7/muscle-05/seek2.py#L230-L255) и [Anatomy](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7889134027) | Ключ `geometry=femur`, точный ID родителя |
| Большеберцовая справа | 0, `tibia-r` по [индексам](https://github.com/AlexBorovinskiy/home-workouts/blob/c9af1f2404dee1e8ba4f034b20b8d48bb908e9a7/muscle-05/seek2.py#L33-L36) и [QA](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7884108594) | Ключ `geometry=tibia`, точный ID родителя |

**Родители и версия нейтрали seek2 остаются неизвестными.** В
[старой таблице](https://github.com/AlexBorovinskiy/home-workouts/blob/f3a5a607dc7fe99ad9018e5f69f1261878ec3343/experiments/ankle-recalibration/results/engine_leg_contract_e91dccb.json)
(blob `0d3795e13994fe537e11e856ef8476c4924904a8`) есть `root.id → femur-r → tibia-r`.
Её источник — MVP-11, 337 ключей. Для 571 ключа нужна подтверждённая привязка
полных исходных ID к конкретной версии модели и нейтрали. Совпадение движений,
сторона, признак отражения и порядок слотов не устанавливают родителя.

### Первоначальная инструкция для Lead и QA в разрешённой среде

Сверка исходных рядов завершена в [#7895676448](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7895676448).
Для дальнейшего расчёта действуют [условия проверки регистрации](REGISTRATION.md#что-нужно-для-одного-прогона).

1. В новой приватной папке с уникальным ID запуска используйте исходный ZIP
   из передачи. `QA` — чистая копия проверенного импортёра. Переменная
   `SEEK2` указывает на уже доступный там оригинал. Команды ниже здесь
   не выполнялись.

   ```sh
   set -eu
   umask 077
   test "$(git -C "$QA" rev-parse HEAD)" = c9af1f2404dee1e8ba4f034b20b8d48bb908e9a7
   (cd "$QA/muscle-05" && python3 -B check_input.py "$SEEK2")
   ```

2. Сохраните действующие проверки [Seek2](https://github.com/AlexBorovinskiy/home-workouts/blob/c9af1f2404dee1e8ba4f034b20b8d48bb908e9a7/muscle-05/seek2.py#L67-L109)
   и [состава архива](https://github.com/AlexBorovinskiy/home-workouts/blob/c9af1f2404dee1e8ba4f034b20b8d48bb908e9a7/muscle-05/seek2.py#L230-L255). Сверьте
   25 уникальных членов, CRC, хеши ZIP и B, `schema=claude-v5d-ct-replay-v1`,
   `sourceCommit=52660aa992b9c9d488b968d9b26e6b4e219cdadf`,
   `inputProvenance.shoulder` с `par_binding.json`,
   общий снимок входов и хеш упорядоченной таблицы `meshes`
   `41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8`.
   Нужны 160 экземпляров, 107 использованных записей из 139 и 30 индексированных
   зеркальных экземпляров. При любом сбое остановиться без чтения старого вывода.
3. На той же проверенной копии B извлеките `frames[*]` в сохранённом порядке.
   Сверьте полный хеш шкалы выше по `t,phase,pelvisDropMm[,holdUntil]`.
   После проверки ID и маршрута сравните хеши `matrices[19]` и `matrices[0]`
   тем же способом `<16d` с двумя открытыми рядами. Пример для уже проверенного
   объекта `model = Seek2(...)` в процессе QA. `source` — JSON свежего успешного
   запуска `check.py` на закреплённых входах. Этот фрагмент на B здесь не запускался.

   ```python
   import hashlib, json, struct
   from seek2 import require

   fields = ("t", "phase", "pelvisDropMm", "holdUntil")
   keys = [{k: f[k] for k in fields if k in f} for f in model.frames]
   clock = json.dumps(keys, separators=(",", ":"), allow_nan=False).encode()
   require(hashlib.sha256(clock).hexdigest() == source["clock"]["sha256"], "clock")
   for slot, bone in ((19, "femur"), (0, "tibia")):
       mesh = model.meshes[slot]
       require(mesh["id"] == bone+"-r" and mesh["geometry"] == bone, "slot")
       h = hashlib.sha256()
       for f in model.frames:
           h.update(struct.pack("<16d", *f["matrices"][slot]))
       require(h.hexdigest() == source["bonesRightF64LESha256"][bone], bone)
   ```

   При несовпадении остановитесь и локализуйте первый различающийся ключ
   в закрытой среде. Даже совпадение двух хешей не проверяет остальные
   158 слотов, родительство или работу ядра.
4. После подтверждения всех ID и нейтрали в [ядре на базе 63a1954](https://github.com/AlexBorovinskiy/home-workouts/blob/63a1954bfad0e5ec25b329adfa90b109fb534c81/motion-core/kinematics.mjs#L76-L128)
   проверьте ровно один матричный источник на звено до построения карты.
   При пропуске, повторе, неверном родителе, нечисловых или недопустимых
   матрицах остановитесь. Возьмите исходную нейтраль `N` из версии модели,
   кадр 0 только при явно подтверждённой привязке. Корневой родитель — мир.
   По §06 через `bindRig` вычислите `Bᵢ = inv(Nₚ) Nᵢ`. На каждом ключе
   `Δᵢ = inv(Wₚ) Wᵢ inv(Bᵢ)` берёт **исходного** родителя. В
   `composeMatrixPose` без шарниров `W′ᵢ = W′ₚ Δᵢ Bᵢ` берёт **уже
   восстановленного** родителя. Сохраните исходные коэффициенты близких
   к жёстким преобразований. Не заменяйте отсутствующую Δ единичной.
5. Сравните с исходным B все 16 элементов каждой восстановленной матрицы
   на 571 ключе. Передайте только идентификаторы источников и прогона,
   число сравнений, максимум абсолютного остатка по каждому звену, индекс
   худшего ключа и отдельно ошибку переноса в метрах. Методику приёмки
   выбирает Lead. Между ключами остаётся исходная мировая TRS/SLERP
   с выходом из паузы в 2.5 с. Полная проверка поставки A по §10
   (91 360 матриц, 570 промежутков и 8 дополнительных времён, камера,
   опоры и перемотка) остаётся отдельной. Решений по P0 и выпуску здесь нет.

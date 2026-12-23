# ENGINE-01 A · плечевой пояс и плечевые кости исходной par A

Изолированный [источник шести поз](shoulder.mjs) на базе `6f30af4118f137e02805c97beca7ddf6f8e527a8`.
Все шесть ролей имеют подтверждённый вход **par A**. Для каждой стороны есть свои постановки C05.
Для обеих сторон используются одни и те же два сигнала движения производителя. Дополнительные
суставные траектории в baseline не заданы. Статус `unregistered`. Для seek2 B проверено 0/571 ключей.
Плеер, предплечья, кисти, шея и голова в этот расчёт не входят.

## Запуск без сети

Проверено на Linux x86-64 в Node 22.16.0 и 24.22.3. Передавайте абсолютные пути.
`PROJECTION` указывает на точную `thorax.projection` из #7956534783,
`UPPER` на `shoulder.projection`. Храните проекции вне Git.

```sh
cd experiments/engine-01-a-shoulder-source
node check.mjs --projection "$PROJECTION" --upper "$UPPER" --source-only
node test.mjs "$PROJECTION" "$UPPER"
node check.mjs --projection "$PROJECTION" --upper "$UPPER" --par-replay "$PAR_JS"
```

Только для последней команды нужен `PAR_JS` — локальный `replay-data.js` исходной par A,
22 173 151 байт, SHA-256 `d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662`.
Порядок получения эталона описан в [инструкции корпуса](../engine-01-a-thorax/README.md).
[CLI](check.mjs) сначала проверяет зависимости и источники, вычисляет все времена,
проверяет контрольные варианты и синхронно выводит `forecast-frozen`. Только потом обращается
к файлу цели. Сверяются длина, хеш, заголовок, ramp, 160 ID с геометрией и все часы.
JS читается как данные. Нужны код 0 и вторая строка `complete`. Для `--source-only`
поле `reference=null`. Ошибка возвращает код 1.

### Повторное получение проекций

Для [извлечения](extract.py) нужны Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0 и
[семь исходников](../engine-01-a-c05-witness/witness.py#L23-L32) в `PUBLIC_DIR`.
Восьмой файл `RAMP` — точный `trunk_arms_glideBs3par.json` из `par_sources.json`.
`LOCAL` — новый личный каталог вне checkout. Готовые проекции не требуют исходных ZIP.

```sh
umask 077
export UPPER="$LOCAL/shoulder.projection" PROJECTION="$LOCAL/thorax.projection"
python3 -I -B extract.py --source-dir "$PUBLIC_DIR" --ramp "$RAMP" --out "$UPPER"
python3 -I -B - "$PUBLIC_DIR" "$PROJECTION" <<'PY'
import runpy, sys
data = runpy.run_path("../engine-01-a-thorax/source.py")["project"](sys.argv[1])
with open(sys.argv[2], "xb") as f:
    f.write(data)
PY
```

| Вход | Байт | SHA-256 |
|---|---:|---|
| Корпус и часы | 234176 | `513f0977c8f4a2e9a964a66838d2e46fb52bbc3e690935e6dc26490cdaff7eb6` |
| Шесть постановок, хеши буферов, точки LP2/r5 и мировой угол | 95388 | `98895f06e505d70dd7129b9e60ca5b18cf4d7fd941a8b34d954ad7109492d1f0` |
| Исходный ramp | 1207696 | `0322929d3555c591342081c9f1e7eff994a42a9abc8c02337026b174e6591164` |

## Что именно задаёт производитель

[Сборщик par A](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L68-L124)
запускает [C07s](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L39-L81)
с проверенными рядами для 571 ключа. Параметр `C_i` — полная матрица
`C05.frames[0].matrices[i]` в явно выбранной сборщиком постановке при нулевом опускании.
Это транспортный референс. Анатомическая нейтраль не определена. Первые позы целевых рядов
в прогнозе не используются. [pose_change](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07/build.py#L33-L38)
сохраняет исходные оси и координату Z. Мир +X вперёд, +Y вверх, +Z вправо.
Матрицы по столбцам, длины в метрах, углы в градусах, время в секундах. Для плоской точки
`T(p)` задаёт перенос на `(p.x,p.y,0)`.

- **G** для обеих ключиц и лопаток. `G(t) = T(L1_t) Rz(up_ref − up_t) T(−L1_ref)`.
  Берутся `L1` и `trunk_up_deg` из r5 `rows.control_95_5[0]` и LP2 `rows.candidate`.
  Четыре роли попадают в ветвь `else` C07s. Вход T1 в решателе отсутствует.
- **H** для обеих плечевых костей. `H(t) = T(shoulder_t) Rz(worldDeg_t) T(−shoulder_ref)`.
  Обе точки `shoulder` даёт [lumbopelvic.py](https://github.com/AlexBorovinskiy/home-workouts/blob/11dbf0775f897bb01ce171909bed1a906b8f1b26/experiments/ankle-recalibration/analysis/lumbopelvic.py#L91-L130)
  через те же ряды r5 и LP2. Это модельная точка. Одноимённое поле ramp разошлось с LP2
  на всех 571 ключах. Из [trunk_arms.py](https://github.com/AlexBorovinskiy/home-workouts/blob/a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661/experiments/ankle-recalibration/analysis/trunk_arms.py#L27-L42)
  нужен `shoulder_flexion_deg` расписания `arms_forward_ramp`. Это мировой угол от вертикали вниз.
  Для всех ключей он равен `arm_world_angle_deg` и `90 × drop_mm / max(drop_mm)`.
- В [composeMatrixPose](../../motion-core/kinematics.mjs#L77-L113) подаются два вычислительных
  преобразования и шесть полных постановок при единичных служебных связях.
  `W_i(t) = G(t) C_i` или `W_i(t) = H(t) C_i`. Каждая роль получает позу один раз.
  Дерево носит вычислительный характер. Положение плечевого сустава и нативное родительство не установлены.

### Идентичность и границы

[Карта ролей](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/shoulder/integrate.py#L70-L80)
совпадает с [обозначениями верхнего генератора](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L45-L46).
В таблице первые 12 символов SHA-256 полного ID в UTF-8, постановки Float64LE,
сырых и локально ориентированных позиций Float32LE. Последний столбец указывает отсутствующее
для B поле `frames[].delta`. Оно не требуется для par A.

| Слот | Роль | Вход A | ID | C05 | mirrorZ | Сырые позиции | Локальные позиции | B не проверена |
|---:|---|---|---|---|---|---|---|---|
| 129 | LA_clavicle | G | fa51a8e68fd6 | 274deed75e32 | да | e407c4fde82d | b06a47c561f9 | L.C |
| 130 | LA_scapula | G | 6439f44b7803 | b36b6098f7c7 | да | 61a209a812e3 | 5cd602114a34 | L.S |
| 42 | LA1H | H | a2b2d193e785 | eb2dbe3707de | да | d7d82f278b45 | 22293730fcd8 | L.H |
| 131 | RA_clavicle | G | 7d0f3c75fcc2 | 0ad6247cab7d | нет | e407c4fde82d | e407c4fde82d | R.C |
| 132 | RA_scapula | G | 06a7d5bc81a8 | 120b9fc08c7f | нет | 61a209a812e3 | 61a209a812e3 | R.S |
| 72 | RA1H | H | 834bfd1c7484 | 655cca728d29 | нет | d7d82f278b45 | d7d82f278b45 | R.H |

- C05 `3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c`, `frontal-chain-c05/squat-r5-frontal-c05.zip`,
  blob `bdb796e4981658004197f34541ecdd5084b69aea`, 50 581 610 байт, SHA-256
  `c9816dfa919a3dffd022f50e900dceaae0d17e3b44b516fa79b94fb80781cea6`.
  Проверяются CRC 19/19, `replay-data.js` SHA-256 `30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35`,
  `modelRevision=5` и таблица 160 экземпляров `41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8`.
- [Верхний экспорт](https://github.com/AlexBorovinskiy/home-workouts/blob/00d58361cd247c5cd0a76e1eeea911b25f6a342a/qa/ct-v5d-upper-assets.mjs#L46-L102)
  сохраняет ID, позиции и индексы. [Сборщик](https://github.com/AlexBorovinskiy/home-workouts/blob/00d58361cd247c5cd0a76e1eeea911b25f6a342a/qa/build-squat-mvp.mjs#L114-L171)
  различает CTShoulder и AAH. В `mvp-report.json` C05 SHA-256 `ff3d4290dc0ccb24d32e5ab8895f0c219139470cf3f0dd288d54d3560c51018a`
  указан `upperAssetManifestSha256=07aa4af2bf5b0384054c932edff348c4cf28b1519051da2208b17ad8bcef5220`.
  Проверены готовые байты C05. Отдельный архив атласа не использован.
- В истории C05 уже есть [отражение в системе грудины](https://github.com/AlexBorovinskiy/home-workouts/blob/3844e39a665f6ffedd9b9ff9f134deb3607e8290/experiments/ankle-recalibration/analysis/girdle_mirror_left.py#L22-L36)
  и [коррекция руки](https://github.com/AlexBorovinskiy/home-workouts/blob/4814b37cc69b029099503390d4af467fd94786ad/experiments/ankle-recalibration/analysis/arm_adduct.py#L1-L24).
  [Фронтальная стадия](https://github.com/AlexBorovinskiy/home-workouts/blob/efbbb27017bf62e658f18766b3cf7800718b36ae/experiments/ankle-recalibration/analysis/frontal_chain.py#L23-L31)
  переносит обе группы с коррекцией T4. В парной геометрии C05 три правых буфера
  и шесть экземпляров. Слева `mirrorZ` требует смены знака Z и порядка обхода треугольников
  только при подготовке геометрии. Плечевые кости имеют по 309 вершин и 1764 индекса Uint16LE.
  У ключиц по 91 932 вершины, у лопаток по 398 004, без индексов. В приёмнике парных подстановок нет.
- r5 `30e58d4082af49b1647e159bde86184be10ba068`, LP2 `11dbf0775f897bb01ce171909bed1a906b8f1b26`
  blob `25e3f991596a0315fa88af70d2e71460b161cb2f`. В исходном `a2c8f24fe61dac1e30ce4fa865d0f4fda32fd661`
  и в снимке LP2 один blob ramp `183cf8ec791235d2ee717efc020c150ad0237bbd`.
  [Проверка производителя](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/shoulder/par_preflight.py#L68-L129)
  связывает его с lower и LP2. Часы, включая фазу, глубину и удержание, имеют SHA-256
  `b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3`.

Для B понадобятся подлинные [отдельные поправки L/R](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L218-L232)
из `shoulder01.coupled/1`. Его `C` и `S` уже включают перенос туловища, `H` задаёт
свой мировой перенос. Повторная поправка к готовым мировым позам недопустима.
Модуль не принимает этот экспорт и не восстанавливает его по эталонным движениям.

## Проверка автора

`await createShoulderSource(projectionBytes, upperBytes)` принимает два `Uint8Array`,
фиксирует копии до первого `await` и возвращает `clock`, `records`, `ids`, `provenance`,
`checkRouting()` и `sample(t)`. Выход `world[slot]` доступен для чтения.
Между ключами [штатный интерполятор](../engine-01-a-offline-player/importer.mjs#L219-L260)
работает с готовыми мировыми позами каждого экземпляра. Удержание от 2 до 2,5 с включительно.
Порядок хеширования — сначала ключи, затем арифметические середины соседних времён и пробы
`1.999999, 2.000001, 2.25, 2.499999, 2.5, 2.500001, 2.55, (2.5+t286)/2`,
внутри времени слоты по таблице, затем столбцы Float64LE. Первая середина после нижнего ключа
попадает в удержание. Последняя проба проверяет середину активного перехода после паузы.
Обратная и перемешанная перемотка воспроизвели все коэффициенты побайтно.

| Прогноз до открытия A | SHA-256 |
|---|---|
| 571 ключ | `63180d7175891026f6d9abf6a92d7c1ca14f4a2d05f0e9828db7fff2ce48b799` |
| Глубокий ключ 285 | `bea8cee0ed87ffce88a82ce1034db78462853ca4af24f688c91689a1df249cf4` |
| Все 1149 времён | `d36d02ba48e63f0f3ad26088c831b02ed1b617f8a942634c87e3bcb18235168a` |

Отдельный результат исторического сборщика par A, ZIP SHA-256
`4a25a76b1dd1a9041fe0bbbb09167f35e4e90eb3b11d8499b96698e2dcb4e7ff`, CRC 19/19.
Части геометрии 01 и 07 совпали с C05 побайтно. В CLI проверяется член JS.
Ключи предсказаны без чтения эталона. В промежутках обе стороны используют один алгоритм.

| Участок | Времена | Матрицы | Макс. разница коэффициента | Макс. сдвиг начала, мм |
|---|---:|---:|---:|---:|
| Ключи | 571 | 3426 | 3.331e-16 | 2.255e-13 |
| Середины | 570 | 3420 | 9.021e-16 | 2.238e-13 |
| Пробы | 8 | 48 | 7.772e-16 | 1.119e-13 |

[Отрицательные контроли](controls.mjs) по #7977503648 и #7985009453 используют только
вычисленные позы par A. Начало цикла служит исключительно для выравнивания заведомо ошибочных
вариантов. Значения ниже относятся к началам координат, без оценки поверхностей и суставов.

- На глубоком ключе перенос плечевых костей вместе с T1 дал 99,56 мм слева и 88,47 мм справа.
  Для ключиц и лопаток совпадение с переносом T1 сохраняется до округления вследствие общего G.
  Разделение ролей дополнительно проверено изолированным сдвигом каждого из шести входов на 10 мм.
- Диагностическое отражение правого локального движения относительно соответствующего родителя
  дало у левой плечевой кости 13,16 и 13,15 мм при двух порядках калибровки. Статические
  относительные движения ключицы и лопатки в par A скрывают эту ошибку. Прямая перестановка
  сторон внизу различима для каждой пары. Изменённые ID, хеши и флаги отражения отвергаются.
- Лишнее применение `W_T1(t) W_T1(0)⁻¹` к готовым позам дало внизу 554,11–640,65 мм
  при совпадающих концах. Это намеренная ошибка контрольного варианта par A.
  Полная либо промежуточная FK и анатомическая регистрация не заявляются.

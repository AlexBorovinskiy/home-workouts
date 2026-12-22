# ENGINE-01 A · Левое колено 40 → 21

Изолированный расчёт в системе отражённых локальных буферов производителя. На входе — мировые позы обоих бёдер и правой большеберцовой кости из закреплённого `lower`. Поза левого бедра берётся из `bones_left.femur` на каждом времени. Регистрация таза к этому бедру неизвестна. Перенос между сторонами проверяет согласованность одного источника. Нативную анатомию слева он не устанавливает.

## Запуск

Node 22.16.0 или 24.22.3, little-endian. Из каталога `experiments/engine-01-a-left-knee` с доступными локальными Git-объектами выполните

```sh
node check.mjs --source-only --git
node --test test.mjs
node check.mjs --c05 --git
```

Первая команда читает только `lower` и код. Третья отдельно проверяет четыре объекта на оригинальной оболочке c05. Git работает без автоматической загрузки. Позиции из дорожки c05 не подаются в прогноз.

На машине QA без Git укажите в `LOWER` абсолютный путь к `PUBLIC_JSON/squat_frames_glideBs3par.json` из уже проверенного переноса bc1de484. Нужны четыре файла JS этого каталога и неизменённые `knee.mjs`, `archive.mjs`, `importer.mjs`, ядро и Three из прежних зависимостей. Сначала выполните

```sh
export LOWER
node check.mjs --source-only --lower "$LOWER"
node --test test.mjs
```

Запишите `reportSha256`. Только для отдельной сверки с разрешённым оригиналом укажите `SEEK2_ZIP` и выполните

```sh
node check.mjs --seek2 "$SEEK2_ZIP" --lower "$LOWER"
```

Команда фиксирует прогноз, численные остатки по lower и SHA-256 отчёта до первого обращения к ZIP. Сверьте `forecast-frozen` в stderr с хешем первого запуска. [Штатный импортёр](../engine-01-a-offline-player/importer.mjs) проверяет реальные объекты, [читатель](../engine-01-a-offline-player/archive.mjs) требует точный архив и дорожку B. Проверяются также часы и побайтовое соответствие рядов 40 и 21 производителю. При ошибке код возврата 1 и `blocked:true`.

При наличии двух уже разрешённых оригиналов из [контракта правой пары](../engine-01-a-offline-player/README.md) можно дополнительно проверить сам стык с `preparePair`.

```sh
node check.mjs --seek2 "$SEEK2_ZIP" --lower "$LOWER" --right-check "$ATLAS_TRACK" "$KNEE"
```

Это отдельная сверка `S (delta_R × bind_R) S` с зафиксированной локальной серией. Она выполняется **после** проверки B. Штатный правый модуль сам требует подлинные B, трек, отчёт и геометрию. Без опции поле `rightContractCheck` равно `null`. Данные и матрицы остаются локально.

## Основание

- [Экспортёр 52660aa](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/export_frames.py#L40-L72), blob `6566ee19bbfb47eb231e8e2be33b70fcaeda1df6`. Метры, +X вперёд, +Y вверх, +Z вправо, 16 коэффициентов по столбцам. [Файл lower](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/results/squat_frames_glideBs3par.json) имеет 2 943 105 байт, Git blob `643b9b0ca99fe01cfcf00577054637bb0aa9ea2f`, SHA-256 `faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443`.
- [Манифест par](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_sources.json) и [привязка](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_binding.json) закрепляют этот вход. [Сборщик](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L63-L67) и [его проверка](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L92-L107) используют `geometry` и `mirrorZ` исходной таблицы c05. [Разбиение](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L70-L79) и [запись B](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_coupled.py#L80-L107) сохраняют нижние слоты 0–41.
- Оболочка c05, Git blob `bdb796e4981658004197f34541ecdd5084b69aea`. [Проверка буферов](geometry.mjs) сверяет номер, полный ID, группу, ключ геометрии, флаг отражения, отсутствие индекса, точные Float32LE и каждую перестановку углов треугольника. Бёдра 19/40 — `femur-r/l`, голени 0/21 — `tibia-r/l`. Только у левых `mirrorZ=true`. Геометрия не меняется.
- [Модуль правого колена](../engine-01-a-offline-player/knee.mjs) проверяет `lower` через `readProducer`. Использовано [то же ядро 63a1954](https://github.com/AlexBorovinskiy/home-workouts/blob/63a1954bfad0e5ec25b329adfa90b109fb534c81/motion-core/kinematics.mjs#L77-L113), что в [QA #7898570620](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7898570620). Существующие функции и их контракты сохранены. Доступный режим не воспроизводит донорский расчёт углов.
- По [Anatomy #7954162164](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7954162164) и исходному экспортёру полная локальная поза `D_R = inverse(W19) × W0` отражается как `D_L = S × D_R × S`, где `S = diag(1,1,−1,1)`. [Ядро](left.mjs) получает `W40` и `D_L` с единичными служебными связями и возвращает `W40 × D_L`. Первая поза нигде не назначается нейтралью.
- Только 571 ключ рассчитан ядром. В 570 серединах и восьми пробах вокруг 2–2,5 с [worldPlayback](../engine-01-a-offline-player/importer.mjs#L219-L260) семплирует уже вычисленные мировые позы. Удержание включает 2,5 с. Промежуточная FK отсутствует.

## Авторская проверка

На обеих версиях Node получен одинаковый `reportSha256` — `fd2aca86878b9819d5941b8c4de1b38e1d6bf96f6a32aa73bccac4750c5d6bf1` (UTF-8 JSON объекта `source` без пробелов). Хеш прогноза 571 мировых матриц левой голени — `0592f97453daa12be548d7d9c7e6efad79c5d17c188f402d2394933f3f342b2e`, binary64 LE по времени и столбцам. Ряд `bones_left.tibia` выбирается для сверки после фиксации хешей прогноза.

| Сверка внутри lower | Число | Макс. по коэффициенту | Макс. по началу, мм |
| --- | ---: | ---: | ---: |
| Ключи | 571 | 3,331e−16 | 2,499e−13 |
| Середины | 570 | 5,552e−16 | 2,499e−13 |
| Пробы | 8 | 2,221e−16 | 2,499e−13 |

На c05 сопоставлены 1 111 620 отражённых вершин, включая повторы, и 370 540 треугольников. Для всех 634 735 020 пар положений проверено `W_L p_L` против `S (W_R p_R)` из lower. Максимальное расхождение у бедра 0 мм, у голени 4,776e−13 мм.

[Тест](test.mjs) использует первую позу только как алгебраический отсчёт для намеренной ошибки. Копирование правого прироста при правильно отражённой исходной связи совпадает на концах, но расходится на 569 внутренних ключах. Внизу оно сдвигает начало координат на 63,77 мм. Это контроль ошибки системы координат. Применена прежняя диагностика QA 1e−8 по коэффициенту, без анатомических порогов.

**Граница проверки.** На этом хосте оригинал B и правые донорские файлы не открывались. Сверка с точной B 0/571, `--right-check` и независимый запуск QA ожидаются. По исходному отчёту нельзя присвоить приёмку B, регистрации, плеера или P0.

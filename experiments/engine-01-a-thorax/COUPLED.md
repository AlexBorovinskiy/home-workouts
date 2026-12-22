# ENGINE-01 A · Мировые поправки к грудной клетке и пояснице

Изолированный расчёт для 42 объектов. Плеер и команды [par A](README.md) остаются прежними.
[QA #7956534783](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7956534783) проверил абсолютный прогноз par A из точной проекции.
Для перехода к B нужен отдельный оригинал `shoulder01.coupled/1`.
На момент передачи выполнены синтетические тесты и проверки отказов.
**Реальный расчёт B и сверка B — 0/571.** Регистрация корня, N128 и parent19 остаётся открытой.

## Запуск без сети

Используйте Node 22.16.0 или 24.22.3 на little-endian машине. Установка зависимостей не нужна.
Из каталога `experiments/engine-01-a-thorax` выполните синтетический тест без входных файлов.

```sh
node --test test-coupled.mjs
```

Для QA также подходит уже подготовленная папка `RUN` из [прежнего переноса](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7955292288).
В её `experiments/engine-01-a-thorax` рядом с исходным `thorax.mjs` нужны четыре новых файла этой ревизии
(`coupled-world.mjs`, `coupled.mjs`, `check-coupled.mjs`, `test-coupled.mjs`). Git и Python при запуске не используются.

На разрешённой машине укажите в переменных пути к разным локальным обычным файлам вне Git.

| Переменная | Оригинал | Байт | SHA-256 |
| --- | --- | ---: | --- |
| `PROJECTION` | Байты штатного `source.py` из прежнего переноса | 234176 | `513f0977c8f4a2e9a964a66838d2e46fb52bbc3e690935e6dc26490cdaff7eb6` |
| `COUPLED` | Исходный экспорт производителя par, sensitivity, gain 1 | 2191786 | `6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a` |
| `SEEK2` | Только для последующей сверки, неизменённый ZIP seek2 B | 56131164 | `989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222` |

Сначала рассчитайте прогноз. Команда не принимает цель.

```sh
node check-coupled.mjs --source-only --projection "$PROJECTION" --coupled "$COUPLED"
```

Сохраните `keySha256` и `allSha256`. При успехе `reference=null` и `seek2BKeys=0`.
Для отдельной сверки на той же машине выполните следующую команду.

```sh
node check-coupled.mjs --seek2 "$SEEK2" --projection "$PROJECTION" --coupled "$COUPLED"
```

Она повторно строит прогноз только из двух исходников. Сопоставьте оба хеша с первым запуском.
В stderr выводится `forecast-frozen` после фиксации прогнозов и до первой проверки наличия ZIP.
Затем [штатный читатель](../engine-01-a-offline-player/archive.mjs) проверяет ZIP, B replay
(`69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae`), таблицу и часы.
Геометрия не распаковывается. Сверяются полные ID, времена, фазы, глубины, hold, два угловых поля и позы.
Успешный отчёт в stdout содержит только агрегаты. При отказе код выхода 1 и `blocked:true`.
При отсутствии экспорта ожидается `coupled-file`, при несовпадении размера — `coupled-size`,
при подмене байтов — `coupled-identity`. Автопоиска, генерации и отката на par A нет.

## Границы и происхождение

- [Производитель, профиль par](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L39-L47)
  закрепляет три входных Git blob, сборщик и SHA-256 par A. [Экспорт](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L218-L263)
  задаёт поля, порядок столбцов, шесть допущений и статус баланса.
  Профиль и gain установлены по [публичной сводке](https://github.com/AlexBorovinskiy/home-workouts/blob/75021854b4f8ee3dbacc0713495a73fec3bb7efb/experiments/ankle-recalibration/results/shoulder01_coupled_summary_par_gain1.0.json)
  и точному SHA-256. В самом формате нет отдельных полей `profile` и `gain`.
  [Привязка](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_binding.json)
  совпадает с проверенной [Trainer #7955902258](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7955902258) зависимостью B.
- Вход [createCoupledForecast](coupled.mjs) принимает только два набора байтов.
  [Часы и группы](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_preflight.py#L132-L159)
  сверяются на 571 ключе. Проверяется симметрия возврата шести каналов.
  Два боковых раздела проверяются по форме и конечности, их движения исключены.
  Для шести мировых дельт обязательны конечные 16 чисел, аффинная последняя строка
  и [проверка жёсткости ядра](../../motion-core/kinematics.mjs#L9-L18) через `composeMatrixPose`.
  Единичные связи здесь служат только для проверки формата. Начальная дельта проверяется
  с допуском сборщика 1e-9. Нейтраль из первой позы не выводится.
- [Порядок сборки](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_coupled.py#L62-L92)
  и [разбиение](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L70-L79)
  задают `W_B = D_world × W_A` в метрах, +X вперёд, +Y вверх, +Z вправо.
  Из широкой группы T здесь взяты только слоты 108–119 и 135–159. У слотов 102–106 соответственно L1–L5.
  Опора 107, голова, шея, ключицы, лопатки и руки в результат не входят.
- [Вычислительный слой](coupled-world.mjs) получает от `thorax.mjs` только ключи.
  [worldPlayback](../engine-01-a-offline-player/importer.mjs#L219-L260) семплирует уже исправленные мировые матрицы
  по объектам. Удержание включает 2,5 с. Зарегистрированная и промежуточная FK 0.
  В SHA-256 входят binary64 LE в порядке ключей, затем 570 середин и 8 проб, внутри каждого времени
  по возрастанию слотов и по столбцам. Отдельный хеш ключей покрывает 23 982 матрицы, общий — 48 258.
  Условия сравнения совпадают с [диагностикой par A](check.mjs).
- [Синтетика](test-coupled.mjs) использует собственную шкалу, разные некоммутирующие преобразования
  и отдельное умножение по коэффициентам. Она проверяет порядок, подмену уровня, повтор исходной позы,
  сдвиг часов, потерю удержания, неизменяемость, исключение плечевого пояса и отказы реального CLI.
  На Node 22.16.0 и 24.22.3 получен один синтетический SHA-256
  `78d82c10b960029b7516b197fbd04ff02e849a19d3f0c61e151022c394129607`.
  Он относится только к тесту. Для исходной B ожидаемые матрицы и хеш прогноза не задаются.

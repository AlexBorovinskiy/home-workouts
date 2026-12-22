# ENGINE-01 A · T12 и грудная клетка из LP2

[Адаптер](thorax.mjs) вычисляет исходную дорожку **par A** до поправок связанного генератора. Здесь «поставка А» обозначает инженерную работу над общим плеером, а `par A` — конкретную дорожку исходной сборки. Для `seek2 B` рассчитано **0** ключей. Режим изолирован от интерфейса. Статус `unregistered`. Регистрация корня, N128 и parent19 остаётся открытой.

## Запуск из корня ветки

Проверено с Node 22.16.0 и 24.22.3, Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0 и Git 2.56.1. Установка JS-пакетов не нужна. Первые две команды не принимают эталон. Для третьей нужен отдельный локальный `replay-data.js` исходной дорожки A.

```sh
cd experiments/engine-01-a-thorax
node check.mjs --source-only
node --test test.mjs
node check.mjs --par-replay "$PAR_JS"
```

- Входы — [семь открытых объектов](../engine-01-a-c05-witness/README.md) из локального Git. Имена для передачи через `--source-dir "$PUBLIC_DIR"` в конце любой команды `check.mjs` заданы в [PUBLIC](../engine-01-a-c05-witness/witness.py#L23-L32). Файлы должны лежать в одной папке, включая точный c05. Тесты используют Git. Автозагрузки нет.
- [Загрузчик](source.py) проверяет происхождение, контрольные суммы, полную таблицу 160 экземпляров и часы lower/LP2 через исходный witness. В локальный канал идут только опора c05 для 43 слотов, именованный ряд r5, геометрия звеньев LP2, часы и поля переноса. В консоли только агрегаты.
- Прогноз на всех временах и контрольные варианты завершаются до открытия цели. Без цели `reference=null`. При несовпадении источника, цели, часов, контрольных вариантов или коэффициентов CLI возвращает код 1. Сравнение принимает только исходный A SHA-256 `d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662`, 22 173 151 байт. JS разбирается как данные, без исполнения.

Для повторения авторской сверки годится и отдельный checkout [исторического сборщика](https://github.com/AlexBorovinskiy/home-workouts/tree/368d3b457df0e29b4f6a1fcdadd59a3671d813f2). В нём нужны закреплённые коммиты c05, r5, lower и LP2 из [seek2.pending.json](../engine-01-a-root-pelvis/seek2.pending.json). После `--source-only` в каталоге сборщика выполните следующие команды. `LOCAL` — существующий личный каталог вне Git с новыми именами файлов.

```sh
umask 077
export OPENBLAS_CORETYPE=Haswell OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -I -B bs3soft/par_base.py --out "$LOCAL/base.zip"
export PAR_JS="$LOCAL/replay-data.js"
python3 -I -B - "$LOCAL/base.zip" "$PAR_JS" <<'PY'
from sys import argv
from zipfile import ZipFile
with ZipFile(argv[1]) as z, open(argv[2], "xb") as out:
    out.write(z.read("replay-data.js"))
PY
```

Вернитесь в каталог адаптера и выполните `node check.mjs --par-replay "$PAR_JS"`. Архив и JS остаются локально.

## Откуда берутся позы

1. [LP2](https://github.com/AlexBorovinskiy/home-workouts/blob/11dbf0775f897bb01ce171909bed1a906b8f1b26/experiments/ankle-recalibration/analysis/lumbopelvic.py#L90-L130) экспортирует `rows.candidate` и `params.geometry`. [Проверка входов](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/shoulder/par_preflight.py#L68-L127) задаёт 571 отсчёт. Из нижнего ряда используем середину между двумя центрами и время. Из LP2 — S1, L1, `pelvis_pitch_deg`, пять `lumbar_levels_deg` снизу вверх и `trunk_up_deg`.
2. [Сборщик par](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/bs3soft/par_base.py#L68-L124) использует [c07s](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L21-L31) и [pose_change](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07/build.py#L33-L43). [Именованные опоры](https://github.com/AlexBorovinskiy/home-workouts/blob/368d3b457df0e29b4f6a1fcdadd59a3671d813f2/c07s/build.py#L44-L79) — c05 при нулевом опускании, `lumbopelvic_r5.rows.control_95_5[0]` и `squat_frames_v5d_r5.frames[0]`. Это исходная привязка переноса. Нейтраль и анатомические шарниры не определяются. Опорой не служит первый ключ par.
3. В мире +X вперёд, +Y вверх, +Z вправо. Метры, матрицы по столбцам. Для каждой опоры `Bᵢ = T(−aᵢ_ref) Cᵢ`, где C — её матрица c05. `Gᵢ(t) = T(aᵢ(t)) Rz(αᵢ_ref − αᵢ(t))`. У S1 (107) это центр таза и его наклон. У L5…L1 (106…102) — начало и накопленный угол соответствующего звена, с начальным направлением и длиной из LP2. У T12 (111) — экспортированная точка L1 и угол верха туловища.
4. Граница расчёта — `G₀ B₀` у крестца. Шесть полных локальных преобразований `Bₚ⁻¹ Gₚ⁻¹ Gᵢ Bᵢ` подаются в [composeMatrixPose](../../motion-core/kinematics.mjs#L77-L113) с единичными служебными связями. Произвольного подбора смещений нет. Перенос грудины, рёбер и остальных грудных позвонков на ключах задаётся `W₁₁₁(t) C₁₁₁⁻¹ Cᵢ`. Слоты 108…119 и 135…159 сохраняют отдельные полные ID. Ключиц, лопаток, шеи, головы и рук в выходе нет.
5. API `await createThoraxSource(bytes)` проверяет точный вывод `project()`. `sample(t)` возвращает неизменяемые `world[slot]` для 42 объектов. На ключах и в удержании доступны также `anchor` и шесть `locals`. На свободном времени `mode=world-interpolation` и `locals=null`. [Штатные часы и интерполятор](../engine-01-a-offline-player/importer.mjs) работают с двумя вычисленными соседними ключами каждого объекта. Удержание включает 2,5 с. Промежуточная FK не заявляется.

## Проверка автора

Отпечаток прогноза до открытия A и с эталоном совпал. SHA-256 `07c7102bebf31d08032d3634fe278440e0d8cc2661d5ee7bcbb9fb4613e1a4ec` для Float64LE по ключу, затем по возрастанию 42 слотов и по столбцам. Штатный сборщик отдельно воспроизвёл ZIP `4a25a76b1dd1a9041fe0bbbb09167f35e4e90eb3b11d8499b96698e2dcb4e7ff` и хеш JS выше. Вычисления на ключах независимы от эталонных строк. Между ключами обе стороны используют одно соглашение плеера.

| Пробы | Грудная клетка | Поясница | Макс. разница коэффициента | Макс. смещение начала, мм |
| --- | ---: | ---: | ---: | ---: |
| 571 ключ | 21 127 | 2 855 | 1,22 × 10⁻¹⁵ | 4,48 × 10⁻¹³ |
| 570 середин | 21 090 | 2 850 | 9,99 × 10⁻¹⁶ | 3,47 × 10⁻¹³ |
| 8 дополнительных времён | 296 | 40 | 7,77 × 10⁻¹⁶ | 3,00 × 10⁻¹³ |

Преднамеренные ошибки на par A сместили начало T12 до 25,2085 мм при жёстком креплении к S1 и до 7,8432 мм при заморозке локальных смещений c05. Игнорирование удержания дало 0,8250 мм в 2,25 с. Жёсткий перенос от уже интерполированной T12 дал до 0,00046233 мм на отдельных объектах. Это контроль чувствительности расчёта. [#7944811556](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7944811556) и [#7946715599](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7946715599) относятся к другой дорожке B и своим метрикам. Новых критериев приёмки нет.

## Чего не хватает для B

[Генератор](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L182-L195) пересчитывает поясницу. [Экспорт](https://github.com/AlexBorovinskiy/home-workouts/blob/52660aa992b9c9d488b968d9b26e6b4e219cdadf/experiments/ankle-recalibration/analysis/shoulder_coupled.py#L218-L234) формирует мировые поправки к par A. Для текущего участка нужны `shoulder01.coupled/1`, 571 строка `frames[i]` с теми же `t, phase, pelvisDropMm, holdUntil` и `delta.T`, `delta.L1`…`delta.L5` по 16 коэффициентов. T строится через грудину (159). [Сопоставление групп](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/integrate.py#L70-L81) и [порядок](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_coupled.py#L62-L92) задают `W_B = D_world W_A` на ключах. Для S1 поправки нет. После этого требуются новые полные локальные преобразования, затем интерполяция. [seek2 сохраняет обе дорожки](https://github.com/AlexBorovinskiy/home-workouts/blob/6cce7c4bc7c740054083758b78b2b685918fd142/shoulder/par_seek_batch.py#L42-L55).

[Публичная сводка](https://github.com/AlexBorovinskiy/home-workouts/blob/75021854b4f8ee3dbacc0713495a73fec3bb7efb/experiments/ankle-recalibration/results/shoulder01_coupled_summary_par_gain1.0.json) даёт размер 2 191 786 байт и SHA-256 `6aa3895605c80203cda9750f851ebafbf99212cf2d153120c78db805dc99975a`, но не содержит `frames`. Следующий вход для Lead и QA — проверяемая выборка этих шести полей из точного экспорта производителя в уже разрешённой среде. Подстановка единичных поправок и обратное восстановление из B исключены.

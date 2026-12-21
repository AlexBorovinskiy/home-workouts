# ENGINE-01 A · независимая стойка c05 для 107, 127 и 128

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
`N19 = I` относится к системе донора. Эти данные здесь не использованы.
Lead и Anatomy по-прежнему нужны версия модели, источник корня, роли ground
и 107/127/128, локальные системы и хеши буферов, общая нейтраль, явный
`parentId` по полному ID и обе точки сустава. Прямой расчёт стойки не устанавливает
эти поля. Приёмка плеера и ENGINE остаётся отдельной задачей.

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

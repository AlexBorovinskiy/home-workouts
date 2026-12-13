# Правая нога c06 · инвентаризация для ANATOMY

[Контракт #7678450841](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7678450841) · [right.json](right.json) · базовый [manifest](../manifest.json).
Проверены метаданные семи отдельных сеток. Регистрация ориентиров остаётся открытой.
Для просмотра JSON не нужны сетки. Для воспроизведения из этой папки нужны Git, Python 3, NumPy и объекты из refs. В неполном клоне один раз получите отсутствующие объекты.

    python -c 'import json,subprocess; refs=json.load(open("right.json"))["refs"]; subprocess.run(["git","fetch","--depth=1","origin",*refs.values()],check=True)'
    python check.py

Проверка читает Git в памяти, заново строит пакет и сравнивает все поля. Проверяет 14 SHA-256, жёсткость преобразований, отвергает три подмены (body, хеш, матрица). Только явный --write обновляет JSON. Ветка пилота не содержит исходных сеток в этой папке.

## Как сопоставить

Ключи source раскрываются через refs. Путь local относится к подготовленному дереву experiments/ankle-recalibration на trajectory. Цепочка описана в fetch-inputs.sh, analysis/prepare_data.py, build_sym.py, common.py, render_frames.py и export_frames.py этого дерева. Для аудитов OpenSim используйте [trajectory](https://github.com/AlexBorovinskiy/home-workouts/tree/30e58d4082af49b1647e159bde86184be10ba068/opensim-lab).

* mesh — имя файла в источнике, rigBody — исходная группа. Для движения выбирайте **body** из bones_right. Например, fibula движется своей матрицей, хотя в регистрации входит в tibia_r. Navicular, medial_cuneiform и metatarsal_1 (MT1) имеют разные буферы в системе calcn_r и общую матрицу forefoot. Независимое движение ветвей из неё не получить.
* positionsF32LESha256 хеширует последовательность XYZ float32 LE, npySha256 включает заголовок. Для трёх сеток atlas восстановленный NPY совпал с boundary_poses_tripod_sup.json. Для остальных четырёх хеширован Git-файл. reportedStlSha256 взят из manifests без перепроверки STL, null для atlas из-за отсутствия подтверждённого хеша исходного STL в выбранной цепочке.
* Все матрицы 4×4 column-major, векторы-столбцы, метры. referenceToLocal переводит rig donor zero в систему буфера. Для femur это единичная матрица. Для tibia и fibula обращена restToWorld из ct-knee.zip при совпадении хеша позиций. Для calcaneus и трёх сеток стопы использовано C × inverse(G), где G переводит донорские метры в reference, C — опубликованный Kabsch по соответствующим вершинам calcaneus из manifest.json. Это приближённый перенос системы координат. RMS и максимум относятся к обучающим вершинам calcaneus, перенос на другие кости отдельно не проверен.
* standingToLocal обращает localToStanding из кадра 0. Для уже проверенной точки в мире кадра i используйте inverse(bones_right[body][i]). Никакой дополнительной трансформации плеера. Повторно применять referenceToLocal к готовому NPY нельзя.
* **Бедро** берите из femur_right_world.npy. В manifest-world.json обратное преобразование в isolated knee local не воспроизвело ожидаемый хеш. Оба значения сохранены. Причина не установлена, перенос индексов из отдельного коленного отчёта требует проверки соответствия вершин.

## Что ещё разметить

В required перечислены области каждого объекта. Для каждой кости нужны стабильные ID участков и минимум три неколлинеарные гомологичные пары с указанием стороны, версии сетки и локальных метров. Отложите дополнительные независимые пары для проверки. Запишите метод, RMS на fit и held-out, неопределённость и происхождение разметки. Эти поля сейчас null. В проверенных входах не найдено рецензированного набора пар для таких измерений.

| Кость | Что уже опубликовано и где проходит граница применения |
|---|---|
| Femur | results/knee_axis_check.json и analysis/knee_axis_check.py дают центры сфер задних мыщелков и остатки подгонки. Центры лежат вне категории поверхностных ориентиров. Нужны участки обоих мыщелков и надмыщелки. |
| Tibia | analysis/chain3.py использует верхние 25 мм для оси, patella.py берёт передний экстремум в полосе 20–70 мм. Подтвердить плато и бугристость, разметить soleal line и медиальную лодыжку. |
| Fibula | analysis/fibula_mobility.py использует среднее нижних 40 мм. Нужна ручная проверка латеральной лодыжки и головки. |
| Calcaneus и MT1 | plantar-regions.json содержит r-heel и r-mt1 для опоры. Они не подтверждают заднюю пяточную бугристость, sustentaculum или основание MT1. |
| Navicular и medial cuneiform | Проверены файлы и общая система координат. Нужны бугристость и подошвенно-медиальный участок соответственно. |

См. также журнал #3, комментарии 7402543815 и 7409359879 о срезах и планах локализации. Геометрические признаки и опорные зоны исключены из landmarkIds и patchIds. Новые точки мышц не назначались.

Источник сеток — [BoneHub Educational Atlas, Visible Human Male](https://huggingface.co/datasets/BoneHub/visible-human-3d-models), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) по CT-SOURCE.txt, manifest.json, manifest-world.json и donorToReferenceM. Сведения о преобразованиях взяты из проекта. Отдельное разрешение на распространение сторонних аннотаций не установлено. Здесь только метаданные и ссылки, без КТ, поверхностей и координат прикреплений.

"""SOL · распределение ориентиров одного проверенного черновика (#8035708378).

python3 -B muscle-01/sol-review/fit_distribution.py --validated "$CHECKED_DRAFT"

Передайте один файл после Independent.validate. Проверка происхождения и сеток
остаётся в исходном редакторе. Храните JSON-отчёт локально. Для каждой кости
count и byComponent показывают число точек всего и по компонентам отдельно
для fit и heldOut. Граничные метки и пометки в расчёт не входят.

Дополнение к отчёту (#8039300854) — список bones[кость].heldOutNearestFit
в порядке входных heldOut. В каждой строке heldOutIndex и nearestFitIndex
отсчитываются с нуля во всём landmarks[кость] файла с указанным draftSha256.
Поле distanceMm даёт евклидово расстояние по localM в миллиметрах до ближайшей
fit той же кости среди всех её компонентов. При равных расстояниях выбирается
меньший индекс fit. Без fit оба поля nearestFitIndex и distanceMm равны null.
Без heldOut список пуст. Расстояние не доказывает независимость контроля
и не измеряет ошибку регистрации.

Для fit поле maxPairDistanceMm даёт наибольшее евклидово расстояние между
двумя localM в миллиметрах. normalizedSingularValues содержит три сингулярных
числа центрированной матрицы n×3 по убыванию, делённые на наибольшее.
Отношения безразмерны, меньшие значения отражают меньший разброс поперёк
главного направления. Сравнивайте их вместе с размахом.

При n < 2 обе меры равны null. При нулевом размахе нормировка не определена
(null). После центрирования возможны не более n−1 ненулевых чисел. Для пары
получаем [1, 0, 0], для тройки последнее число всегда ноль. С точностью до
ошибок округления у точек на прямой второе и третье числа равны нулю,
у точек в плоскости третье число равно нулю.
Порогов и решения о пригодности нет. Регистрация, остатки и ошибка вдали
не вычисляются. Успешная запись отчёта даёт код 0 при любом разбросе.
"""
import argparse
from collections import Counter
from itertools import combinations
import math
from pathlib import Path
import sys

import numpy as np

from geometry import BONES, require, sha
from review import LIMIT, decode_json, fields, pack


def fit_metrics(points):
    if len(points) < 2:
        return dict(maxPairDistanceMm=None, normalizedSingularValues=None)
    span = max(math.dist(a, b) for a, b in combinations(points, 2))
    ratios = None
    if span:
        # Subtract a common origin first to retain small differences far from zero.
        x = np.asarray(points, dtype=np.float64)
        x = (x - x[0]) / span
        s = np.linalg.svd(x - x.mean(axis=0), compute_uv=False)
        # Enforce only the algebraic dimension bound after centering, never a cutoff.
        k = min(3, len(points) - 1)
        ratios = (s[:k] / s[0]).tolist() + [0.0] * (3 - k)
    return dict(maxPairDistanceMm=span * 1000, normalizedSingularValues=ratios)


def held_out_nearest_fit(fit, held_out):
    """Both lists contain (original landmark index, local metres) for one bone."""
    rows = []
    for index, point in held_out:
        distance, nearest = min(((math.dist(point, q), i) for i, q in fit), default=(None, None))
        rows.append(dict(heldOutIndex=index, nearestFitIndex=nearest,
                         distanceMm=None if distance is None else distance * 1000))
    return rows


def fit_distribution(validated):
    """Summarise bytes from one independent reviewer without reading the atlas."""
    doc = decode_json(validated)
    meta = doc["meta"]
    require(meta["schema"] == "SOL-independent/1" and meta["status"] == "UNKNOWN" and
            meta["scope"] == "SEARCH_ONLY" and meta["reviewer"] in ("A", "B") and
            meta["side"] == "R" and meta["units"] == "m" and meta["registration"] is None
            and meta["anatomicalAcceptance"] is None, "expected an independent SOL draft")
    fields(doc["landmarks"], BONES, "landmarks")
    bones = {}
    for bone in BONES:
        marks = doc["landmarks"][bone]
        require(type(marks) is list and len(marks) <= 100, "landmark list")
        counts = {"fit": Counter(), "heldOut": Counter()}
        points = {role: [] for role in counts}
        for index, mark in enumerate(marks):
            role = mark["role"]
            if role == "boundary":
                continue
            require(role in counts and mark["category"] is None and
                    mark["heldOutResidualM"] is None, "control role")
            component = mark["component"]
            part = doc["search"][component]
            require(part["bone"] == mark["bone"] == bone and part["mask"] == mark["mask"] and
                    part["mesh_sha256"] == mark["mesh_sha256"] and mark["face"] in part["faces"],
                    "control source")
            counts[role][component] += 1
            point = mark["localM"]
            require(type(point) is list and len(point) == 3 and
                    all(type(v) in (int, float) and math.isfinite(v) for v in point), "localM")
            points[role].append((index, point))
        bones[bone] = {role: dict(count=sum(c.values()), byComponent=dict(c))
                       for role, c in counts.items()}
        bones[bone]["fit"].update(fit_metrics([p for _, p in points["fit"]]))
        bones[bone]["heldOutNearestFit"] = held_out_nearest_fit(points["fit"], points["heldOut"])
    return dict(scope="FIT_DISTRIBUTION_ONLY", status="UNKNOWN", reviewer=meta["reviewer"],
                side=meta["side"], draftSha256=sha(validated), bones=bones)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--validated", type=Path, action="append", required=True, help="SOL-independent/1")
    args = parser.parse_args()
    if len(args.validated) != 1:
        parser.error("Укажите ровно один проверенный черновик.")
    try:
        with args.validated[0].open("rb") as stream:
            result = pack(fit_distribution(stream.read(LIMIT + 1)))
    except (ValueError, KeyError, TypeError, OSError, RecursionError, OverflowError, np.linalg.LinAlgError):
        sys.exit("Не удалось обработать проверенный черновик SOL. Отчёт не создан.")
    sys.stdout.buffer.write(result)


if __name__ == "__main__":
    main()

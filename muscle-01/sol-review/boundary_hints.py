"""Необязательный локальный отчёт SOL по #8027990407.

python3 -B muscle-01/sol-review/boundary_hints.py --validated "$CHECKED_DRAFT"

Передайте один черновик, уже проверенный Independent.validate. Инструмент
не проверяет исходные сетки или происхождение файла. В possibleGroupBoundary
приведены пары группы и метки, в possibleSamePoint — пары меток. Индексы
считаются с нуля в landmarks[bone] файла с указанным SHA-256. Храните отчёт локально.

Группа относится ко всей исходной грани. Для двух меток на одной грани
внутри компонента и кости требуется точное числовое равенство и weights,
и localM поэлементно. Округления нет. Расхождение даже на единицу последнего
разряда может оставить возможную пару за пределами отчёта. Это соглашение
о записи, без анатомического радиуса или оценки неопределённости.

Любое число подсказок, включая ноль, даёт код 0. Вопрос об исключительности
граничных категорий остаётся за Anatomy и Codex Lead. Статус UNKNOWN сохранён.
"""
import argparse
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import sys

from geometry import BONES, require, sha
from independent import CONFLICTS, LABELS
from review import LIMIT, decode_json, pack


# The same unordered pair can occur in several rules. No transitive closure.
PAIRS = frozenset(frozenset(pair) for rule in CONFLICTS for pair in combinations(rule, 2))


def boundary_hints(validated):
    """Read the bytes returned by Independent.validate without touching its session."""
    doc = decode_json(validated)
    meta = doc["meta"]
    require(meta["schema"] == "SOL-independent/1" and meta["status"] == "UNKNOWN" and
            meta["scope"] == "SEARCH_ONLY" and meta["reviewer"] in ("A", "B") and
            meta["side"] == "R" and meta["units"] == "m" and meta["registration"] is None and
            meta["anatomicalAcceptance"] is None and meta["labels"] == LABELS and
            meta["conflicts"] == CONFLICTS,
            "expected an independent SOL draft")
    group_pairs, point_pairs = [], []
    for bone in BONES:
        seen = defaultdict(list)
        marks = doc["landmarks"][bone]
        require(len(marks) <= 100, "landmark list")
        for index, mark in enumerate(marks):
            if mark["role"] != "boundary":
                continue
            component, face = mark["component"], mark["face"]
            part = doc["search"][component]
            require(part["bone"] == mark["bone"] == bone and part["mask"] == mark["mask"]
                    and part["mesh_sha256"] == mark["mesh_sha256"], "source identity")
            category = mark["category"]
            require(category in LABELS[bone] and type(face) is int and face in part["faces"],
                    "boundary reference")
            where = dict(bone=bone, component=component, face=face)
            ref = dict(index=index, category=category)
            for group in LABELS[bone]:
                if (frozenset((group, category)) in PAIRS and
                        face in doc["labels"][component][group]):
                    group_pairs.append(dict(where, group=group, boundary=ref))

            point = (component, face, tuple(mark["weights"]), tuple(mark["localM"]))
            for previous in seen[point]:
                if frozenset((previous["category"], category)) in PAIRS:
                    point_pairs.append(dict(where, first=previous, second=ref))
            seen[point].append(ref)

    return dict(scope="REVIEW_HINTS_ONLY", status="UNKNOWN", reviewer=meta["reviewer"],
                draftSha256=sha(validated), possibleGroupBoundary=group_pairs,
                possibleSamePoint=point_pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--validated", required=True, type=Path, help="SOL-independent/1")
    args = parser.parse_args()
    try:
        with args.validated.open("rb") as stream:
            report = boundary_hints(stream.read(LIMIT + 1))
    except (ValueError, KeyError, TypeError, OSError, RecursionError, OverflowError):
        sys.exit("Не удалось прочитать проверенный черновик SOL. Отчёт не создан.")
    sys.stdout.buffer.write(pack(report))


if __name__ == "__main__":
    main()

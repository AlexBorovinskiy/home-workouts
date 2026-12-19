"""Build one closed review archive from the completed, immutable measurements."""
import argparse
import os
from pathlib import Path

from cycle_io import CONTRACT, HERE, ci, m, require, sha
from archive_cycle import compress, geometry, histories
from context_cycle import scene_views
from evidence_cycle import all_evidence, binding, scene_for
from motion_cycle import boundaries
from plates_cycle import plots
import local_cycle
from read_cycle import Cycle
from study_cycle import frozen
from summary_cycle import overview
import tables_cycle as tables


def instructions(study, status, aggregate):
    lines = [
        "MUSCLE-04    /    точный C    /    smooth v5.1    /    "+status,
        "Закрытая диагностическая поставка для QA, ANATOMY и Тренера.",
        "Оригинальные данные и рисунки остаются в разрешённой Library.",
        "Код открытого читателя дублируется в каталоге muscle-04-c-cycle-v51.",
        "Получите SHA-256 ZIP из отдельной записи в журнале или README проекта.",
        "Из каталога кода выполните  python read_cycle.py ZIP SHA256",
        "Достаточно Python 3.11+ и NumPy. Выгрузка вложенных архивов не требуется.",
        "",
        f"Временная сетка содержит {len(study.poses)} записей, включая 309 ключей и 6 точек удержания.",
        f"Для {len(study.selected)} поз вложены 6 дополнительных оболочек и 21 кость той же сборки.",
        "Входы и все геометрические пробы получены на исходном времени C.",
        "kNNN — ключ, mNNN — середина движущегося интервала, h0…h5 — удержание.",
        "xNNN_DDD — доля DDD/256 от движущегося интервала. b — шаг уточнения.",
        "В интервале 154 время движения отсчитывается от конца удержания 2,5 с.",
        "",
        "Быстрый доступ",
        "from read_cycle import Cycle",
        "z = Cycle(path, sha256)",
        "z.verify()",
        "sid = z.report['focus']['samples']['down_gastroc_lat']['step']['left']",
        "raw = z.surface(sid, 'gastroc_lat', 'C')",
        "y = z.surface(sid, 'gastroc_lat', 'F64')",
        "f = z.surface(sid, 'gastroc_lat', 'F32')",
        "tp = z.neighbour(sid, 'tibialis_post')",
        "checks = z.audit(sid)",
        "for side in ('left', 'right'):",
        "    step = z.report['focus']['samples']['down_gastroc_lat']['step']",
        "    print(z.requests(step[side], step['head'], step['peak_change_id']))",
        "",
        "Перебор по z.ids в порядке времени, z.keys по ключам, z.selected по синхронным сценам.",
        "z.poses[sid] хранит время, номер ключа, долю, матрицы и контрольные суммы.",
        "z.targets перечисляет все доступные дополнительные сетки.",
        "Имена четырёх основных сеток — soleus, gastroc_med, gastroc_lat, achilles.",
        "V и C в мировых метрах, F с нулевым началом. C — исходные центры.",
        "ids по столбцам — ID вершины, номер кольца, слот. У полюса слот равен −1.",
        "Ось +X вперёд, +Y вверх, +Z вправо. Геометрия правой стороны.",
        "Исходная V имеет Float32, C имеет Float64. SOL и ACH одинаковы во всех представлениях.",
        "F64 хранит полный выход двух головок. F32 — точное приведение к Float32 с отдельным хешем.",
        "Маска touched хранит охват сжатием, включая распространение на соседние слоты.",
        "Общий торец cap включает внутреннюю перегородку. fixed_rim — внешний обод.",
        "junction отмечает более широкую область перехода.",
        "",
        "Первые пары для проверки    /    t в секундах    /    изменение поправки в мм"]
    for scope, label in (("keys", "По ключам"), ("samples", "С уточнением")):
        lines.append(label)
        for name, r in aggregate["motion"][scope]["F64"].items():
            a, b = r["left"], r["right"]
            lines.append(f"  {name}    {a} → {b}    {study.poses[a]['time']:.17g} → "
                         f"{study.poses[b]['time']:.17g}    ID {r['peak_change_id']}    "
                         f"{r['peak_change_mm']:.8f} мм")
    lines += [
        "",
        "Порядок чтения",
        "timeline.png — шаг и глубины. peaks.png — смена маски на одном ID.",
        "switches.png — границы включения и выключения коррекции и края удержания.",
        "rings.png — локальные проекции. down и up — парные радиальные виды.",
        "В радиальных видах показаны четыре основные поверхности. На листах scene",
        "добавлены все 27 синхронных соседей. Камеры на этих листах боковые и заднебоковые.",
        "В report.json поле rays дополнительно проверяет видимость с соседями.",
        "samples.csv — идентичность, проходы, остатки. shape.csv — грани и объём.",
        "steps.csv — шаг по ключам или всей сетке. dt_s учитывает полсекунды удержания",
        "между ключами 154 и 155. Для движения после паузы используйте выборку от h5.",
        "tibia.csv — дополнительное разложение в системе большеберцовой кости по #7857854637.",
        "Порядок выбора максимумов зафиксирован по мировой системе. Для тех же ID приведены",
        "локальные значения. Секущая — отношение разности к шагу, только на данной сетке.",
        "directions.csv — шесть направлений, вершины, середины рёбер, центры граней,",
        "дополнительно четыре пробы каждой смешанной грани, частично дублирующие основные.",
        "Полоса ON_SURFACE в методе равна 0,001 мм. Для максимума глубины она не применяется.",
        "pairs.csv — включающие пары, строгие пересечения и отдельные классы.",
        "fixed — вся линия лежит на закреплённом основании обеих сторон.",
        "other_cap — участвует целая грань торца, но общая опора не доказана.",
        "mixed — есть вершина торца. outside — таких вершин нет ни на одной стороне.",
        "Отдельные точки, вырождения и копланарные площади записаны отдельно.",
        "Длина отрезка пересечения и глубина измеряются разными способами.",
        "Срез по длине 10⁻⁶ мм нужен только для сопоставления с форматом QA.",
        "labels.csv — перемещение условных меток на ключах по правилу 4. Измеренного",
        "скольжения тканей здесь нет. В одной строке одна пара ведомой и ведущей.",
        "neighbours.csv — синхронные сетки C с исходными и итоговыми пересечениями.",
        "В containment отдельно проверено полное вложение изолированных компонент.",
        "Расстояния по пробам наружной зоны не равны точному минимуму между оболочками.",
        "sections.csv — две раздельные системы по 12 плоскостей, без объединения между системами.",
        "",
        "Подробный отчёт z.report",
        "aggregate — сводка с раздельными знаменателями. focus — восемь пар и стадии на ID.",
        "brackets — выбор интервалов в восьми раундах и конечная пара.",
        "boundaries — включение и выключение поправки, шаг до и после удержания.",
        "stars — обход локального окружения вершины, включая грани с общим индексом.",
        "trace — расписание, происхождение и хеш каждой исходной строки и результата.",
        "representative указывает на побайтно равный вход с общей записью диагностики.",
        "history и trace/fields.npy — стадии по представителям, в порядке need, spread, area, global.",
        "Для проверки по исходным архивам см. verify_cycle.py. Повторный расчёт не нужен.",
        "",
        "Дискретная авторская диагностика. Нет установки в плеер, проверки аппаратного Play,",
        "расчёта сил, физиологической интерпретации или вывода о полном наборе тканей.",
        "Источник и условия использования сохранены в CREDITS.txt.",
    ]
    return ("\n".join(lines)+"\n").encode("utf-8")


def build(study, evidence, bones, skins, status):
    doc, files = geometry(study, bones, skins)
    aggregate = overview(study, evidence)
    local = local_cycle.local(study)
    doc["status"] = status
    doc["purpose"] = "Private offline review by QA / ANATOMY / TRAINER"
    doc["code_sha256"] = {p.name: sha(p.read_bytes()) for p in sorted(HERE.glob("*.py"))}
    doc["method_sha256"] = m.BLOBS
    report = dict(contract=CONTRACT, binding=binding(study), aggregate=aggregate, trace=study.trace,
                  boundaries=boundaries(study.poses, study.temporal, study.audit),
                  tibia=local,
                  matches=study.matches, temporal=study.temporal, history=histories(study, files),
                  audit={s: study.audit[s] for s in study.history}, **evidence)
    files["README.txt"] = instructions(study, status, aggregate)
    files["report.json"] = ci.canonical(report)+b"\n"
    files.update(tables.core(study))
    files.update(tables.movement(study, evidence["labels"]))
    files["tibia.csv"] = local_cycle.csv(local)
    files["neighbours.csv"] = tables.neighbours(study, evidence["neighbours"])
    files["sections.csv"] = tables.sections(study, evidence["sections"])
    files.update(plots(study, evidence["focus"], report["boundaries"]))
    files.update(scene_views(study, evidence, bones, skins))
    print("report", sha(files["report.json"]), "aggregate", sha(ci.canonical(aggregate)), flush=True)
    print("packing", len(files)+1, "members", sum(map(len, files.values())), "bytes", flush=True)
    data = compress(files, doc)
    check = Cycle(data, sha(data))
    require(check.verify() == len(study.poses), "readback")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("scene", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--status", choices=["REVISE", "REVIEW_ONLY"], required=True)
    args = parser.parse_args()
    os.umask(0o077)
    m.private_path(args.destination)
    require(not args.destination.exists(), "destination-exists")
    study = frozen(args.root, args.reference, args.scene)
    bones, skins = scene_for(study)
    evidence = all_evidence(args.root, study, bones, skins, 1)
    m.publish(build(study, evidence, bones, skins, args.status), args.destination)

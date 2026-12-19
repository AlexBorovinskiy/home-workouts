"""Allow-listed scalar tables for review. No coordinate, input matrix, log dump or private link."""
import argparse
import json

from read53 import HEADS, Windows53, check

TITLES = dict(zip(HEADS, ("GM", "GL"), strict=True))


def line(*items):
    return "| "+" | ".join(str(i) for i in items)+" |"


def header(*items):
    return [line(*items), line(*["---"]*len(items))]


def label(item):
    return f'{TITLES[item["head"]]} {int(item["id"])}'


def measure(row, field="delta_mm", mode="F64", axes="local"):
    return row["values"][mode][axes][field]


def num(value):
    return f"{value:.8f}"


def paths(doc):
    return sorted(doc, key=lambda tag: (doc[tag]["index"], doc[tag]["id"], tag))


def originals(w, doc):
    table = ["## Прежние точные скобки", "",
             "В каждой строке совпадают времена, ID и исходная геометрия C обеих версий. "
             "Контроль — соседняя половина такой же длительности в v5.3. "
             "Шаг C и поправка вычислены в собственных осях tibia на каждом конце. "
             "Пик относится ко всей указанной головке на той же паре F64. "
             "Дополнительные пути могут совпадать или относиться к соседнему интервалу.", ""]
    table += header("k", "ID", "Начало, с", "Δt, мкс", "Шаг C", "v5.2", "v5.3", "Контроль",
                    "v5.3 F32", "Пик / ID", "Проходы v5.3")
    for name in paths(doc["new_paths"]):
        record = doc["new_paths"][name]
        a = doc["old_paths"][name]["levels"][-1]["pair"]
        item = record["levels"][-1]
        b, c = item["pair"], item["sibling"]
        check(a["pair"] == b["pair"], "mismatched-table")
        stamp = w.poses[b["pair"][0]]["time"]
        table.append(line(record["index"], label(record), f"{stamp:.11f}", f'{b["dt_us"]:.4f}',
                          num(measure(b, "raw_mm")), num(measure(a)), num(measure(b)), num(measure(c)),
                          num(measure(b, mode="F32")), f'{num(measure(b, "peak_mm"))} / {measure(b, "peak_id")}',
                          "→".join(map(str, b["rounds"]))))
    return table


def refined(w, doc):
    table = ["## Новые уточнения внутри тех же окон", "",
             "Отбор Д фиксирует максимум отклонения вектора равномерного шага от соседних шагов данной "
             "головки. Отбор Г закрепляет пробу с максимальным шагом в углах сменившейся грани. "
             "Первая величина — шаг на выбранной равномерной паре, далее показаны уровни деления "
             "на 8, 32 и 128 при том же ID. Правая часть таблицы относится к уровню 7. "
             "Пик — максимум среди всех ID этой головки на последней паре.", ""]
    table += header("k", "Отбор", "ID", "Начало L7, с", "Δt L7, мкс", "L0", "L3", "L5", "L7",
                    "Контроль L7", "F32 L7", "Пик / ID")
    for name in paths(doc["extras"]):
        r = doc["extras"][name]
        levels = r["levels"]
        choice = "Г" if w.run["tracks"][name]["probe"] else "Д"
        t = levels[-1]["pair"]
        stamp = w.poses[t["pair"][0]]["time"]
        table.append(line(r["index"], choice, label(r), f"{stamp:.11f}", f'{t["dt_us"]:.4f}',
                          *[num(measure(levels[j]["pair"])) for j in (0, 3, 5, 7)],
                          num(measure(levels[-1]["sibling"])), num(measure(t, mode="F32")),
                          f'{num(measure(t, "peak_mm"))} / {measure(t, "peak_id")}'))
    return table


def crossings(w, doc):
    table = ["## Те же обратные пробы после смены метода", "",
             "Каждая строка начинается с переключения v5.2 на последней скобке. "
             "Для того же ID ведущей поверхности и того же прохода показаны все найденные переключения "
             "на соседних записях v5.3 **внутри всего окна**. "
             "Отдельно указаны перемещение выбранной проекции в tibia, изменение поправки целевого ID, "
             "пик головки и два минимума от пары граней на финальной F64 до ведущей сетки. "
             "Если совпадения нет, положение нового события неизвестно.", ""]
    table += header("k", "ID", "Проба / проход", "Грани v5.2", "Грани v5.3", "Начало, с", "Δt, мкс",
                    "Проекция", "Шаг ID", "Пик / ID", "Минимумы")
    titles = dict(TITLES, soleus="SOL")
    unique = set()
    for name in paths(doc["new_paths"]):
        spec = doc["new_paths"][name]
        for event in doc["migration"]["by_old_event"][name]:
            p = event["prior"]
            it, master, idx = p["probe"]
            leading = spec["index"], label(spec), f"{titles[master]} {int(idx)} / {it}", "→".join(map(str, p["faces"]))
            if leading in unique:
                continue
            unique.add(leading)
            if not event["current"]:
                table.append(line(*leading, "нет", *["—"]*6))
            for v in event["current"]:
                when = w.poses[v["pair"][0]]["time"]
                gap = [s["by_mode"]["F64"]["patch"]["min_mm"] for s in v["endpoints"]]
                table.append(line(*leading, "→".join(map(str, v["faces"])), f"{when:.11f}",
                                  f'{v["motion"]["dt_us"]:.4f}', num(v["nearest_step_mm"]),
                                  num(v["target_mm"]), f'{num(v["peak_mm"])} / {v["peak_id"]}',
                                  " → ".join(f"{x:.5g}" for x in gap)))
    return table


def shapes(doc):
    table = ["## Изменение площади на прежних скобках", "",
             "Максимум абсолютного изменения отношения площади треугольника к исходной площади C "
             "между двумя записями, вне торца, в F64. Количество граней с изменением больше 0,02 "
             "служит описанию по #7861349638. Последний столбец — изменение отношения сумм площадей "
             "на постоянной нижней полосе этой же головки.", ""]
    table += header("k", "ID", "v5.2", "v5.3", "Контроль v5.3", "Грани v5.2 → v5.3", "Полоса v5.3")
    geom, time = doc
    for name in paths(time["new_paths"]):
        r = time["new_paths"][name]
        items = geom["regions"][r["head"]]["events"][name]
        a, b, c = items["v52"]["pair"], items["v53"]["pair"], items["v53"]["sibling"]
        table.append(line(r["index"], label(r), *[num(x["shape"]["F64"]["face_ratio_step"]["outside_cap"][0])
                                                   for x in (a, b, c)], f'{a["count"]} → {b["count"]}',
                          num(b["fixed_step"])))
    return table


def components(doc):
    table = ["## Наблюдаемые вклады", "",
             "Знаковые изменения суммы радиальных вкладов F64 на целевом ID. "
             "Положительное направление идёт от центра кольца наружу. "
             "Вторая величина включает только дополнительное сжатие сверх прямого запроса. "
             "Векторный итог учитывает поворот радиуса. Для прежних событий ниже показан спуск, "
             "для новых путей обе фазы. Маска здесь относится к целевому ID.", ""]
    table += header("k", "ID", "Серия", "Запрос", "Распространение", "Кольцо", "Объём",
                    "Шаг", "Проходы", "Маска совпала")
    for group, version in (("old_paths", "5.2"), ("new_paths", "5.3"), ("extras", "L7")):
        for name in paths(doc[group]):
            t = doc[group][name]
            if group != "extras" and (t["index"] > 154 or name.startswith("eighth_")):
                continue
            step = t["levels"][-1]["pair"]
            table.append(line(t["index"], label(t), version, *map(num, step["parts"]["signed_mm"]),
                              num(measure(step)), "→".join(map(str, step["rounds"])),
                              "да" if step["same_bit"] else "нет"))
    return table


def direct(doc):
    table = ["## Прямые пробы у новых пиков", "",
             "Показаны изменения участия прямых проб в пределах трафарета 5 × 5 на последней "
             "паре уточнения целевого ID. Здесь сохранены случаи, когда обе записи пробы есть "
             "в журнале и оба ближайших треугольника вне исключения. Расстояния независимо "
             "пересчитаны по всей поверхности на входе этого прохода. "
             "«Общие» показывает, в скольких общих позах соответствующего окна у двух версий "
             "записи этой пробы совпали или обе отсутствовали. Соседство само по себе не "
             "устанавливает причинный вклад отдельной пробы.", ""]
    table += header("k", "ID", "Проход", "Проба", "Ведущая", "Грани", "Расстояния, мм",
                    "Участие", "Общие")
    titles = dict(TITLES, soleus="SOL")
    for name in paths(doc["extras"]):
        spec = doc["extras"][name]
        for gate in doc["forward"][name]["target"]["gates"]:
            test, info = gate["observation"], gate["prior"]
            kind = "V" if test["kind"] == "vertex" else "F"
            r = gate["endpoints"]
            table.append(line(spec["index"], label(spec), test["iteration"], f'{kind} {test["probe"]}',
                              titles[test["master"]], "→".join(str(x["face"]) for x in r),
                              " → ".join(f'{x["all_triangles"]["unsigned_mm"]:.9f}' for x in r),
                              "→".join(str(int(x["retained"])) for x in r),
                              f'{info["identical"]}/{info["times"]}'))
    return table


def generate(w):
    motion = json.loads(w.files["motion.json"])
    geom = json.loads(w.files["geometry.json"])
    top = ["# Таблицы ограниченного теста v5.3", "",
           "Значения длины приведены в мм. Основной показатель — норма изменения вектора поправки "
           "в системе tibia в F64. k означает интервал k–k+1. Время задаётся исходными часами плеера. "
           "Указан старт каждой проверяемой пары. Повторяющиеся времена и обратный ход нельзя "
           "считать независимыми повторами. Цифры округлены только при выводе.", ""]
    lines = top + originals(w, motion) + [""] + refined(w, motion) + [""] + crossings(w, motion)
    lines += [""] + components(motion) + [""] + direct(motion) + [""] + shapes((geom, motion)) + [""]
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("packet")
    p.add_argument("sha256")
    args = p.parse_args()
    packet = Windows53(args.packet, args.sha256)
    packet.verify()
    print(generate(packet), end="")

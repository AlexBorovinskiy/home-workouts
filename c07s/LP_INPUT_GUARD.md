# c07s · явный выбор входа LP

[Адаптер](lp_input_guard.py) принимает только `baseline` или `lp2` вместе
с полным ожидаемым Git blob SHA-1 поясничного входа. Оба аргумента обязательны.
В [штатном загрузчике](build.py#L10-L19) остаётся путь без суффикса. Даже на
дереве кандидата он даёт старый LP. Запуск штатной сборки после проверки
снова выбрал бы старый LP. Для будущей отдельной пробы нужно передать
проверенные таблицы напрямую.

## Как проверить

В корне этой ветки нужны Git и Python 3.12 со стандартной библиотекой.
Для клона без нужных объектов получите четыре коммита и родителя до паузы.
Последний нужен только для отрицательного контроля.

```bash
git fetch --no-tags origin \
  adeb2c970f52b3896fd4a04aa8fd2f3d4bb2a1f2 \
  e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2 \
  37f43f8822f8504c379a03f24c4a7acb0d34f2b9 \
  ed0ab1046bb63dfeac2b2026f105e601ff4d1996 \
  70adf0e97aee5f12a27423879c9c19948531f37a

python3 -B -S c07s/lp_input_guard.py baseline 927a26701a0df3745af8883f4e6c0c3f0e82038f
python3 -B -S c07s/lp_input_guard.py lp2 351056eaf4c4eb79d40ecbb97710575cc221efc3
python3 -B -S c07s/test_lp_input_guard.py
```

По умолчанию в stdout идёт только JSON происхождения `c07s.lp-inputs/1`.
Для сохранения используйте `--out`. Перенаправление оболочки через `>`
может затереть файл ещё до запуска проверки. Ключ `--verify` дополнительно
требует полного совпадения с ранее полученным JSON, включая вложенные поля.
Записи из JSON не могут менять выбор входов.

```bash
set -eu
d=$(mktemp -d)
sha=351056eaf4c4eb79d40ecbb97710575cc221efc3
python3 -B -S c07s/lp_input_guard.py lp2 "$sha" --out "$d/lp2.json"
python3 -B -S c07s/lp_input_guard.py lp2 "$sha" --verify "$d/lp2.json"
```

## Происхождение

За основу взят манифест `c07s/manifest.json` с blob
`4e9c2f235b75bb4734801c62dca6fcb19c9bb161` на
`e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2`. Все четыре пути ниже даны
относительно `experiments/ankle-recalibration/results/`.

| Роль | Файл | Коммит | Git blob |
|---|---|---|---|
| lower, оба | `squat_frames_glideBs3.json` | `37f43f8822f8504c379a03f24c4a7acb0d34f2b9` | `af2ecb306e64e439389fb40684bd9c12d6551e62` |
| ramp, оба | `trunk_arms_glideBs3.json` | `37f43f8822f8504c379a03f24c4a7acb0d34f2b9` | `d5c28d59b0721ae26d10e26864ff89c01281a6d7` |
| LP, baseline | `lumbopelvic_glideBs3.json` | `37f43f8822f8504c379a03f24c4a7acb0d34f2b9` | `927a26701a0df3745af8883f4e6c0c3f0e82038f` |
| LP, lp2 | `lumbopelvic_glideBs3_lp2.json` | `ed0ab1046bb63dfeac2b2026f105e601ff4d1996` | `351056eaf4c4eb79d40ecbb97710575cc221efc3` |

Для обоих профилей фиксированы `arms_forward_ramp` и `rows.candidate`.
Ноги и ramp привязаны к исходному коммиту c07s даже при совпадении их байтов
в другом дереве. У lp2 меняется только запись LP.

Адаптер сверяет [lp2_preflight.py](lp2_preflight.py) с `adeb2c97` и повторно
использует его `blob` и `validate`. Git читает каждый объект по закреплённым
коммиту и пути с отключёнными replace-объектами. Хеш пересчитывается из
заголовка Git blob и содержимого. Далее проверяются структура, общие 481
ключ, пауза и возврат. Только после успеха возвращаются данные или создаётся
новый файл метаданных. Ошибка выбора или проверки даёт код 2 и пустой stdout.
Существующий файл не перезаписывается.

## Передача будущему диагностическому сборщику

```python
import json
from pathlib import Path
from c07s.lp_input_guard import select

def verified_tables(receipt_path):
    selected = select("lp2", "351056eaf4c4eb79d40ecbb97710575cc221efc3",
                      provenance=Path(receipt_path).read_text(encoding="utf-8"))
    legs, ramp, lumbar, geometry = selected.tables()
    return legs, ramp, lumbar, geometry, json.loads(selected.provenance)
```

`tables()` декодирует те же проверенные байты в памяти. Повторное чтение
из Git или вызов `build.source()` не требуется. В будущий манифест можно
включить последний элемент результата. Сами таблицы остаются локальными.
JSON фиксирует выбор входов и не подтверждает их использование сторонним кодом.

## Контроли и границы

[Тесты](test_lp_input_guard.py) проверяют оба профиля через CLI и Python,
повторное чтение JSON, отсутствие повторного обращения к Git из `tables()`
и отказы при подменах. Среди них старый LP под меткой lp2, его реальные
байты при правильных метках, иные SHA и пути, ноги glideB, ramp v2, иные
коммиты с теми же байтами, неверные расписания, пропуски и дубликаты.

В [#7762517433](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7762517433)
указан baseline `7f35deb9066dd1dbe76017c11d06df6b177651d0` из
`70adf0e97aee5f12a27423879c9c19948531f37a`. Сравнение разобранного JSON
с закреплённым LP c07s показало ровно два отличия. На ключе 240 в
`candidate` и `control_95_5` отсутствует `hold_until=2.5`. Этот старый
объект отклоняется. По одному сообщению нельзя установить, как в самой
проверке QA учитывалась пауза.

Применимость ограничена выбором и целостностью входов. Адаптер не запускает
сборщик, расчёт поз, анализ движения по уровням, проверку контактов или
плеер. Решение о пилоте, оценка контактов и независимая QA остаются открытыми.

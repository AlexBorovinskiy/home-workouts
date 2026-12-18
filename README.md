# INTEGRATION-01 · Офлайн-исходники route_scan для QA

Для [задачи QA #7832206155](https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7832206155) достаточно одного файла [route-sources.tar.xz](route-sources.tar.xz) размером **35 376 байт**. Git, checkout, отдельные данные и сеть в процессе запуска не требуются. Обычный запуск не проверяет гипотезы QA о подмене отчёта и раннем отказе.

## Получение без GitHub DNS на машине QA

В авторизованном GitHub-коннекторе запросите `fetch_file` с `repository_full_name=AlexBorovinskiy/home-workouts`, `ref` из сообщения в issue #3 о передаче пакета, `path=route-sources.tar.xz`, `encoding=base64`. Сохраните декодированный один раз `content` как бинарный файл. Переносите значение целиком через файловый ввод. Если получено текстовое поле с переносами строк, подойдёт `base64 -d content.b64 > route-sources.tar.xz`. Альтернатива — **Download raw file** в разрешённом клиенте GitHub и перенос только архива в рабочий каталог QA. Скачивать весь проект не нужно.

- Git blob архива `b3198840feb143f2aaf68d15ed2ac186b0d6207e`
- SHA-256 архива `6b9c7adb7e4ba4a91e682a4a26ba0b8d64326b0b0d94d9a6dee26dfc140d944d`
- [manifest.tsv](manifest.tsv) содержит для каждого из 48 исходных файлов путь, коммит, исходный путь, Git blob ID, число байтов и SHA-256. SHA-256 самого манифеста `58fecf2e5ba8835b5a9a4192012db5eef199cce52a4e7dba8d3c9f6fcf043ec8`.

## Проверка и распаковка

Команды ниже выполняются в одном сеансе Linux. Нужны tar с xz, sha256sum и Python 3 с NumPy и SciPy, доступными с флагом `-I`. Версии среды сборки — CPython 3.12.14, NumPy 2.3.5, SciPy 1.17.0. Пакет не устанавливает зависимости.

```sh
set -e
echo '6b9c7adb7e4ba4a91e682a4a26ba0b8d64326b0b0d94d9a6dee26dfc140d944d  route-sources.tar.xz' | sha256sum -c -
mkdir -m 700 route-src
tar -xJf route-sources.tar.xz -C route-src
cd route-src
sha256sum -c --quiet SHA256SUMS
python3 -IB -c 'import sys, numpy, scipy; print(sys.version.split()[0], numpy.__version__, scipy.__version__)'
```

Внутри два самостоятельных дерева без символьных ссылок. Контрольные суммы `SHA256SUMS` охватывают все файлы в обоих деревьях. Данные в виде JSON и NPY создаются только локально из синтетического генератора.

### A · Адаптер 857519e4 с его исходным сканером 356f3327

- `fresh.py`, `toy_fixture.py`, `sources.txt` из `857519e4c8a0dbb9dba4da61a1ad0b825a7b421b`.
- 22 файла по исходному `sources.txt` из `356f33270ee646327e3c2dae00fa37d53245dd78`, включая `route_scan.py` blob `0debe136a708a603dbacea0ffdcf77ec80d535ba`.

```sh
python3 -IB adapter/experiments/route-scan-fresh/fresh.py --case declared
```

Ожидается код 0 и `FRESH_REPORT`. Компактный stdout адаптера и исходный JSON сканера различаются. Для независимого опыта QA граница находится в `adapter/experiments/route-scan-fresh/fresh.py`, строки 150–162. У каждого вызова `scan` собственный временный каталог. Файл `env["OUT"]` доступен после завершения дочернего процесса на входе в `_receive(proc, env, hashes)`, до удаления каталога. Здесь QA может поставить собственное наблюдение, зафиксировать полные байты, хеш и идентичность каждого из двух запусков. Адаптер и его манифест не перенастраивать на B.

### B · Отдельный producer 29ccbd6f

Все 22 исходника взяты из `29ccbd6f52a2d64a09d5e856be55ff336ded4901`. Отличается только `route_scan.py`, blob `d50ee1be1ff7272298ff2f926fcd0413724129c8`. Рядом помещена копия генератора из A, blob `0e3a8d4dc04962f2928e12329c5ee3cf3d1e6251`. У дерева B нет зависимости от A.

Подготовка нового каталога синтетики без импорта сканера и без запуска дочернего процесса.

```sh
python3 -IB - <<'PY'
from pathlib import Path
from runpy import run_path
w = Path("case29").resolve()
w.mkdir(mode=0o700)
script = Path("producer/experiments/muscle-functional/route_scan.py").resolve()
generate = run_path("producer/fixture-857519e4/toy_fixture.py")["generate"]
generate(w, script, "declared", w / "registry.json", w / "frames.json")
PY
```

Штатный положительный запуск B из `route-src`. Входы и OUT расположены только в каталоге примера. Не задавайте OUT на существующий ценный файл, поскольку этот producer может удалить его при старте.

```sh
d="$PWD/case29"
env -i OPENBLAS_NUM_THREADS=1 ANKLE_DATA="$d" REGISTRY="$d/registry.json" \
    FRAMES="$d/frames.json" MUSCLES=toy OUT="$d/out.json" \
    "$(command -v python3)" -IB producer/experiments/muscle-functional/route_scan.py
python3 -IB -c 'import json; print(len(json.load(open("case29/out.json"))["rows"]))'
```

Ожидается код 0 и одна строка в отчёте. Для своих ранних отказов QA может отдельно подготовить новый каталог и управлять входами до вызова B. Точка запуска — сам `route_scan.py`, без замены импортов и без обёртки A. При исследовании ненулевых кодов учитывайте `set -e` в примере положительного запуска.

## Воспроизводимость упаковки

Только для пересборки нужен локальный Git с тремя указанными коммитами и их исходными blob. Из каталога с [build.py](build.py) выполните `python3 -IB build.py /path/to/local/home-workouts new-output`. Нужен новый выходной каталог. Используются нормализованный USTAR и XZ preset 6. Байт-в-байт повторено с CPython 3.12.14 и liblzma 5.8.1. Манифест позволяет сверить исходные байты и при отличающейся версии компрессора.

Поставка не включает донорские объекты, маски, реальные координаты, исходные данные кадров, результаты, колёса зависимостей или авторские тесты. Оценка QA, исправление границы очистки и принятие маршрута или сил за пределами поставки.

# SOL-review/1 · выполненные проверки

Инженерная сверка, один локальный браузер. Проверены Python 3.12.14, NumPy 2.3.5, Playwright 1.62.0, Git 2.56.1. Входная страница — корень сервера review.py на 127.0.0.1. Маски в seeds.json и выгрузка без ручных изменений совпали побайтно.

## Вывод команд

```text
python -B seeds.py
tibia {'R.tibia.posterior': 6408, 'R.tibia.posteromedial': 4465, 'R.tibia.exclude': 23333, 'R.tibia.uncertain': 0}
fibula {'R.fibula.head': 1598, 'R.fibula.posterior': 2329, 'R.fibula.exclude': 2609, 'R.fibula.uncertain': 0}
calcaneus {'R.calcaneus.middle': 2196, 'R.calcaneus.lower': 1893, 'R.calcaneus.exclude': 3838, 'R.calcaneus.uncertain': 0}
python -B review.py --verify && python -B review.py --check seeds.json
tibia 153136 cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d
fibula 57344 83e466dbcfb060e70f2fa7f182e6b109fb5ed6f6113a1cca22327b7109e82946
calcaneus 37552 38ff24f84d6b9ced3497ffadc405e9d506d18b5caf77fddd2c2c295be7bc9cad
Seed review SHA-256 7c185b7588a40f5908aac5b50787c2e97a181d749ff64f0fa014361525f310d3
Valid candidate file. Canonical SHA-256 7c185b7588a40f5908aac5b50787c2e97a181d749ff64f0fa014361525f310d3
python -B test.py
PASS 3 bones × 6 nearest-face checks, paint/undo/redo, landmarks, index range
PASS repeat downloads, CLI --check, import/export round trip 7c185b7588a40f5908aac5b50787c2e97a181d749ff64f0fa014361525f310d3
PASS 11 invalid imports rejected without session changes
PASS brush stroke, erase, undo, numeric edit, clear, mask visibility and layout
PASS browser rejected corrupt position buffer
PASS loopback only, no JS errors. Chromium 156.0.8078.79
```

Для каждой из 18 проекций проверен один видимый пиксель у центра. Отдельный расчёт на исходных гранях сравнивает пересечение прямой с плоскостями и выбор ближайшей грани. Проверено по одному ручному тестовому ориентиру для каждой кости в заднем виде. Это временные точки для проверки ввода, они отсутствуют в исходном документе.

Отвергнуты испорченные позиции на стороне Python и браузера. Отвергнуты 11 изменений входного JSON — хеш, единицы, верхняя граница ID, отрицательный и дробный ID, дубликат, тело, ось, смещение локальной точки на 1 мм, сторона и пересекающиеся списки граней. Предыдущий сеанс сохранился. Проверены повторное открытие, изменение кистью, удаление, отмена и повтор, ручная правка ID, сброс, видимость, горизонтальное размещение кнопок при ширинах 390, 1024 и 1440 пикселей.

Локально осмотрены задние проекции трёх костей. Проверка не покрывает каждый пиксель или все браузеры. Корректность исходных анатомических областей, независимая регистрация и динамика не установлены.

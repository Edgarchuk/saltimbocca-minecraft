# Saltimbocca: Chipped Materials

Fabric-аддон 0.2.0 для Minecraft 1.21.1, Java 21 и Chipped 4.0.2. Поставляется в клиентском и серверном архивах Saltimbocca. Имя JAR, mod ID и два существующих registry ID сохранены.

Генератор `expand.py` переносит 4 219 вариантов из `research/chipped-remaining`: кирпич и ткани, восстановленную сосну, древесину кактуса, камень, окна, кровлю и материалы из общего аудита. Для кактуса используются перенесённые модели из закреплённого JAR Chipped, а для кровли — геометрия источников Hearth & Timber. Дубли и записи с блокирующим статусом не регистрируются.

У каждого исходного материала своя обратимая группа `chipped:workbench`. У дверей правильные две половины и один дроп; у двойных плит — два предмета. У соломы сохраняются стадии, пропитка и форма, а модификации поведения не затрагивают штатные блоки Hearth & Timber.

```sh
# JAVA_HOME должен указывать на Java 21. Оба экземпляра должны быть ранее запущены.
bash pack/chipped-brick-wool/build.sh /path/to/fabric-server "$PWD/pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar" /path/to/fabric-client/minecraft
python3 -m unittest discover -s pack/chipped-brick-wool
python3 pack/build.py
```

Чтобы обновить снимок моделей кактуса после проверки новой версии Chipped:

```sh
python3 pack/chipped-brick-wool/expand.py pack/chipped-brick-wool/cactus-models.zip /path/to/pinned-chipped.jar
```

`test/MaterialProbe.java` проверяет рецепты через тот же поиск, что меню Chipped. На отдельном сервере с полной сборкой проверены 4 412 входов: все узоры и исходные материалы, а также контрольные рецепты стандартного Chipped и Every Compat.

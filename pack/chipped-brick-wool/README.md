# Saltimbocca: Chipped Brick & Wool

Тестовый Fabric-аддон для Minecraft 1.21.1, Java 21 и Chipped 4.0.2. Проверен с Lili’s Pottery 1.0.3 и Meadow 1.4.13. Установите одинаковый JAR в `mods` на клиенте и сервере; в одиночной игре — только на клиенте. В Saltimbocca аддон автоматически поставляется и на клиент, и на сервер.

| Исходный материал | Вариант | Оригинальный рисунок Chipped | Верстак |
|---|---|---|---|
| `lilis_pottery:blue_bricks` | `saltimbocca_chipped_materials:offset_blue_bricks` | `chipped:offset_bricks_bricks` | Каменщика |
| `meadow:tweed_wool` | `saltimbocca_chipped_materials:knitted_tweed_wool` | `chipped:knitted_white_wool` | Ткацкий |

Текстуры получены перекраской оригиналов Chipped по яркости в палитры исходных материалов, без изменения координат пикселей и альфа-канала. Рецепты добавляют две собственные группы `chipped:workbench`, а не заменяют штатные рецепты.

```sh
bash pack/chipped-brick-wool/build.sh /path/to/bootstrapped-server "$PWD/pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar"
python3 pack/build.py
```

`test/MaterialProbe.java` проверяет поиск рецепта тем же способом, что интерфейс Chipped. На отдельном сервере с полной сборкой, Wood Good и Stone Zone оба новых блока преобразовались в обе стороны без смешивания со штатными группами кирпича и шерсти. Проверенные рецепты осины и сланца продолжили работать. Сравнение показывает файлы текстур, а не рендер в клиенте.

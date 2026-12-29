# Saltimbocca Vanilla+ 0.1.24-pilot

Minecraft 1.21.1 · Fabric 0.20.1 · Java 21. [Примечания к выпуску](../release-notes/v0.1.24-pilot.md) · [Выпуск и автообновление](deploy/README.md).

Settlement Roads строит более плотные дороги в новых чанках. Path Exponential даёт +25% скорости на их покрытии без предварительной разметки. Для телепортов отдельно запишите путь картой Via Romana и привяжите таблички.

## Предыдущий выпуск 0.1.22-pilot

[Village Spawn Point 6.1](https://modrinth.com/mod/village-spawn-point/version/VXApkWmo) и его библиотека Collective добавлены только на сервер. Мод выбирает деревню для общего спавна при создании нового мира; спавн существующего мира не переносится.

Серверный [Starter Kit 9.3](https://modrinth.com/mod/starter-kit/version/p8DPvKj0) выдаёт при первом входе 6 хлеба, Antique Atlas и «Книгу Сальтимбокки». Набор не выдаётся повторно после смерти. Состав можно менять в [пресете](overrides/server/config/serilum/starterkit/kits/Saltimbocca.txt).

## Предыдущий выпуск 0.1.21-pilot

Серверный [Countered’s Settlement Roads](https://modrinth.com/mod/countereds-settlement-roads/version/u7OLSWhn) заменяет RoadArchitect и строит дороги между деревнями при генерации новых чанков. Старые чанки не пересоздаются. Перед запуском поставьте прегенерацию на паузу.

## Предыдущий выпуск 0.1.20-pilot

[Fabric Tailor 2.5.0](https://modrinth.com/mod/fabrictailor/version/UDZdkBPN) включён в клиентскую и серверную сборки. На клиенте клавиша `K` по умолчанию открывает экран смены скина, где можно выбрать PNG с компьютера. Без мода на клиенте доступна команда `/skin`.

## Предыдущая сборка 0.1.19-pilot

Better Combat 2.4.0 установлен на клиент и сервер. Обычные взмахи от первого лица оставлены Punchy, а от третьего лица Better Combat работает с Fresh Animations: Player Extension через EMF Compat. Для устранения задержки при входе убраны JEI и Mouse Wheelie, оставлен EMI, а предметы Every Compat больше не дублируются во вкладках других модов.

## Предыдущий выпуск 0.1.18-pilot

В выпуск включены «Книга Сальтимбокки» и все 4 219 подготовленных вариантов Chipped: кирпич, ткани, дерево, камень, стекло и кровля.

## Предыдущий выпуск 0.1.17-pilot

Loot & Explore и Illager Invasion заменяют Draugr Invasion на клиенте и сервере. Lootr, классы, их LNE-аддоны и Elder Scrolls Core сохранены. Перед обновлением существующего мира проверьте его копию: предметы, блоки и мобы из удалённого Draugr могут пропасть, а новые структуры появятся в новых чанках.

## Предыдущий выпуск 0.1.16-pilot

RoadArchitect строит сеть между ближайшими деревнями из земляных тропинок, на которых Path Exponential ускоряет пеших игроков и ездовых животных. Via Romana добавляет быстрое перемещение по табличкам после записи маршрута с картой мода. RoadArchitect и Via Romana устанавливаются на клиент и сервер. Не рассчитывайте на автоматическую прокладку дорог в уже сгенерированных чанках; перед обновлением сохраните резервную копию мира.

Собрать локально: `python3 pack/build.py`. Архивы текущей версии: `dist/saltimbocca-0.1.24-pilot.mrpack` и `dist/saltimbocca-0.1.24-pilot-server.zip`. Для серверного архива с Idle Pregen 0.3.0 передайте `--pregen-jar /путь/к/saltimbocca-player-pregen-0.3.0.jar`. Для основного сервера используйте штатное автообновление из GitHub Releases.

## Предыдущий выпуск 0.1.15-pilot

Hands-On Let’s Do и его зависимость Diegesis API удалены с клиента и сервера. Кухонные станции работают как в исходных модах Let’s Do.

## Предыдущий выпуск 0.1.14-pilot

Добавлены все 15 проектов [YUNG’s](https://modrinth.com/user/YUNGNICKYOUNG) с этим названием и файлами для Fabric 1.21.1: Menu Tweaks — только клиент; Cave Biomes с TerraBlender и YUNG’s API — обе стороны; 12 остальных модулей генерации — только выделенный сервер. Better Caves закреплён на 3.1.6: файл 3.1.7 опубликован как `-dev.jar`. Tectonic и Epic Structures сохранены.

На сервер добавлен [неофициальный порт Let’s Do Addon: Structures 1.7.2](https://www.curseforge.com/minecraft/mc-mods/lets-do-addon-structures-unofficial/files/9329900) для Fabric 1.21.1. [Оригинал](https://modrinth.com/datapack/lets-do-addon-structures) не имеет файла для 1.21.1. Порт использует уже установленные Meadow, Vinery и BloomingNature; его JAR не нужен клиентам при подключении к серверу. Модули с пометкой «только сервер» не устанавливаются в клиентский профиль из `.mrpack` и не действуют в одиночной игре из этого профиля.

## Предыдущий выпуск 0.1.13-pilot

На клиент и сервер добавлены [Hands-On Let’s Do 1.4.0](https://modrinth.com/mod/handson-letsdo/version/7k0a2fF1), обязательный [Diegesis API 1.0.0-beta.35](https://modrinth.com/mod/diegesis-api/version/AEFjh7LT), [Spud’s Shops 1.9.0](https://modrinth.com/mod/spuds-shops/version/E9OkDfuk) и [Corn Expansion 1.3.1](https://modrinth.com/mod/lets-do-addon-corn-expansion/version/gluadd4G). Из клиента и сервера удалён Villager Quests & Companions; Draugr, Mebahel’s API и штатная доска WilderNature остаются. Сыроваренные поручения не включены.

У Corn Expansion пустой `data/cornexpansion/recipe/farm_and_charm/cutting_board_assembly/buttery_polenta.json`. [Ресурсный мод Saltimbocca](corn-recipe-fix) помечает только этот путь условием `fabric:false`. Исходный JAR не меняется, рабочий рецепт `cornexpansion:cutting_board_assembly/buttery_polenta` остаётся единственным рецептом поленты для разделочной доски. Исправление автоматически входит в Packwiz, `.mrpack` и серверный ZIP; при обновлении Corn Expansion его нужно перепроверить.

На Java 21 локальный сервер промежуточной сборки `0.1.13-pilot-test.1` дошёл до `Done`, перезагрузил датапаки и сохранил временный мир через `stop`. Без исправления ошибка воспроизводится; с исправлением её нет ни при старте, ни после `reload`. В реестре до и после `reload` найден ровно один ID рецепта поленты для разделочной доски. Несвязанные ошибки рецептов Supplementaries и Witcher остались. Отдельный клиент из `.mrpack` вошёл на `127.0.0.1:25864`; Idle Pregen был на паузе, задач Chunky не было. Механики магазинов и приготовление поленты вручную не проверяли.

## Предыдущий выпуск 0.1.12-pilot

- [Клиент для Modrinth App / Prism Launcher](https://github.com/Edgarchuk/saltimbocca-minecraft/releases/download/v0.1.12-pilot/saltimbocca-0.1.12-pilot.mrpack): импортировать в новый профиль. В архиве манифест и пресеты; лаунчер сам скачивает JAR и ресурспаки.
- [Серверный архив с Idle Pregen](https://github.com/Edgarchuk/saltimbocca-minecraft/releases/download/v0.1.12-pilot/saltimbocca-0.1.12-pilot-server.zip) и [инструкция запуска и прегена](server/OPERATIONS.md).
- `selection.json` — корневой набор; `lock.json` — зафиксированный полный набор с хешами; `packwiz/pack.toml` — сгенерированный Packwiz-профиль. Сторонние JAR не хранятся в проекте.
- `python3 pack/build.py` пересобирает локальные архивы (без Idle Pregen) и Packwiz-метаданные из lock без сети. `python3 pack/build.py --resolve` заново разрешает зависимости через Modrinth; после этого проверьте diff. Полные релизные архивы собирает GitHub Actions по тегу; см. [порядок выпуска](deploy/README.md).

## Что в пилоте

Loot & Explore, Illager Invasion, Elder Scrolls Core, Artifacts, Lootr, Relics RPG + More Relics, все 13 отобранных классовых модов и четыре LNE-аддона, Let’s Do, Tectonic, дороги Countered’s Settlement Roads и ускорение на подходящих блоках от Path Exponential, книжный атлас с выключенным HUD, звук и анимации. DH включён с обеих сторон; Chunky — серверный запасной прегенератор. Нет Waystones, приватов и Voxy. Let’s Do Legacy 1.0.3 исключён: падение на регистрации сети через Architectury 13.0.11 и 13.0.12. Остальные 18 модулей Let’s Do из списка оставлены.

## Русский язык

В новом профиле из `.mrpack` по умолчанию выбран русский язык и включён клиентский ресурспак [`Saltimbocca-RU`](overrides/client/resourcepacks/Saltimbocca-RU). Он дополняет встроенные переводы модов недостающими ключами из `en_us.json`: названиями предметов и блоков, подсказками, сообщениями и пунктами меню. Встроенные переводы сохранены. Новые строки переведены машинно и вычитаны выборочно; текст, зашитый в коде или изображениях, ресурспак не переводит.

Для установленного профиля замените папку `Saltimbocca-RU` в `resourcepacks`, не трогая `options.txt`. В игре выберите русский язык и включите ресурспак, если он ещё не включён. Чтобы исправить отдельную строку, измените нужный ключ в `assets/<namespace>/lang/ru_ru.json` внутри ресурспака и пересоберите `.mrpack`. JAR модов и серверные настройки менять не нужно.

## Статус проверки

В `0.1.12-pilot` на клиент и сервер добавлены [Villager Quests & Companions 5.1.2](https://modrinth.com/mod/mebahels-rpg-villager-quests-and-companions/version/daoqhyDk), [Exposure 1.9.21](https://modrinth.com/mod/exposure/version/V8jUhCBa) и [AppleSkin 3.0.6](https://modrinth.com/mod/appleskin/version/b5ZiCjAr). Только на клиент — [Let’s Do EMI Compat 2.0.3](https://modrinth.com/mod/lets-do-emi-compat/version/8MgqMXii), [EntityCulling 1.12.3](https://modrinth.com/mod/entityculling/version/THpz6wLh) и [ImmediatelyFast 1.6.16](https://modrinth.com/mod/immediatelyfast/version/ttpvWBTI). Базовый [Skill Tree 1.6.1](https://modrinth.com/mod/skill-tree/version/DW1WcXvI) и остальные прежние пины сохранены. More RPG Classes Skill Tree не добавлен.

Локальный выделенный сервер с Idle Pregen 0.3.0 на паузе и Java 21 дошёл до `Done` на новом плоском мире и сохранил мир по команде `stop`. Загрузились 103 задания; проверка структур не выявила недоступных заданий. Для части элитных наград без соответствующих модов используются общие таблицы. Exposure предупредил об отсутствии Easy Anvils. Клиент не запускали; прохождение квестов, спутников, фотографии, подсказки еды, рецепты EMI и рендеринг в мире не проверяли.

В `0.1.11-pilot` добавлен [Lootr](https://modrinth.com/mod/lootr/version/YEKG3CzF) на клиент и сервер. Поддерживаемые контейнеры с таблицей добычи дают личный лут; командная добыча и автоматическое пополнение отключены. Нативный режим личной добычи Draugr на основном сервере оставлен включённым (`sharedDraugrChest: true`). Уже открытые сундуки не восстанавливаются.

В `0.1.10-pilot` клиентский [Shine 1.0.0](https://modrinth.com/mod/shine/version/S3s0aITt) удалён: он загружается до меню, но при рендере мира падает с Sodium 0.8.15, поскольку ожидает точки патча шейдера Sodium 0.6.13. Не использовать экспорт `0.1.9-pilot`. Серверный набор модов не изменился.

В `0.1.8-pilot` Map Atlases удалён и заменён на Antique Atlas 4 (интерфейс карты на клиенте), AA4 Atlas (физическая книга) и Surveyor (данные карты). Старые атласы и метки не мигрируют. Новый атлас крафтится из книги и компаса.

В `0.1.4-pilot` на основном сервере загружены пять модулей Epic Structures (обычный Villages, Witch Huts, Dungeons, Igloo, Jungle Temples) и Profet’s Timber 2.3.11. Существующий мир сохранён; до перезапуска сделана резервная копия. Новые структуры ожидаются при генерации новых участков, не при повторном входе в прегенерированный район. Timber настроен на Shift + топор, расход прочности и лимит 64 брёвен; защита старых построек отдельно не подтверждена. LambDynamicLights добавлен на клиент для света от факела в руке; это визуальный эффект, не серверное освещение. Weather Glass установлен вручную в локальный Prism, вне `.mrpack`.

В `0.1.3-pilot` добавлены Carry On 2.2.8, Dusty Decorations 2.3.2 и Envelope 0.8.2 на клиент и сервер. Выделенный тестовый сервер с ними дошёл до `Done`; механики не проверены в игре. Для Dusty сохранён GeckoLib 4.9.6: Fabric-манифест допускает `>=4.8 <5`, хотя на Modrinth указан файл 4.9.3.

В `0.1.2-pilot` добавлены Smooth Gui, Smooth Hover, Smooth Scrolling, SmoothMenu Refabricated и Smooth Swapping (бета), а также официальный Fresh Animations: Player Extension 1.1 вместо Not Enough Animations. Анимация рук EMF отключена, чтобы первое лицо оставалось за Punchy. Все изменения клиентские. Atmospheric от Team Abnormals не включён: нет Fabric-версии.

В `0.1.1-pilot` исправлены стороны четырёх модов. Fabric Loader останавливался без Lithostitched и Structure Pool API, BloomingNature падал на инициализации без Biolith, а без Path Exponential клиент не мог принять серверный реестр предметов и блоков. Пины не менялись; сервер уже имел все четыре файла.

Локальный выделенный сервер загрузился до `Done`; зарегистрировались заклинания Draugr. Клиент `0.1.1-pilot` с проверенными по SHA-512 файлами запущен через Prism и вошёл на игровой сервер; голосовой мод установил UDP-соединение. Бой вдвоём и визуальную доставку дальних LOD пока не проверяли. Из журнала: Druids не смог загрузить две таблицы добычи свитков (`spell_engine:scroll`), Witcher — часть рецептов рун и глифов. Это не остановило сервер, но соответствующие классовые находки и рецепты нельзя считать рабочими. Перед постоянным миром проверить это, классовые книги LNE, структуру крипты, звук, ресурспаки и получение серверных LOD на чистом клиенте.

Преген DH 3.5.0 запустили на временном мире вдали от спауна (центр 2048, 2048; целевой радиус 32 чанка). Остановили на отметке около 8 чанков. После сохранения в новых `.mca` найдено 256 чанков `minecraft:full`, а в SQLite DH — данные LOD для этой области. Полный радиус не прогоняли. На этом стенде скорость была низкой; перед большим проходом сравнить с Chunky или отдельно проверить C2ME, не добавляя его вслепую.

Хост `ssh minecraft`: установлены Java 21, проверенные файлы сервера и `saltimbocca.service`. Рабочий каталог `/srv/minecraft/saltimbocca/run`. После подтверждения владельцем EULA сервис запущен и включён в автозагрузку. Пилотный мир создан; TCP 25565 проверен снаружи, Simple Voice Chat слушает UDP 24454 (доступность снаружи не проверялась). Белый список и проверка Minecraft-аккаунтов отключены по просьбе владельца (`white-list=false`, `online-mode=false`): при публичном доступе можно войти под чужим ником. На хосте установлен [Idle Pregen 0.3.0](player-pregen/README.md): одна задача Chunky на 1 024 блока от спауна (-336, 448) стартовала после минуты простоя; при входе игрока задача ставится на паузу с сохранением прогресса. Режим вокруг онлайн-игроков отключён. Ниже — результаты тестов предыдущего режима. Клиентский архив не изменился. На отдельном экземпляре на том же хосте два Carpet-игрока в креативном полёте разошлись на восток и запад примерно на 648 блоков каждый за минуту. Версия 0.1.0 держала около 20 TPS, p95 времени тика 29.2 мс, но выбрала оба участка на западной стороне. Версия 0.2.0 на игровом сервере чередует игроков и обрабатывает более крупные участки чаще. В повторном минутном полёте на свежем мире с тем же сидом Chunky обработал 9 участков на обеих сторонах (225 чанков, включая уже готовые, если они были), среднее 19.8 TPS, p95 29.8 мс и один максимальный тик 790 мс. После выхода обоих за 15 секунд не стартовало новых задач.

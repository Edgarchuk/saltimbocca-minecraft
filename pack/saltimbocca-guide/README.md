# Книга Сальтимбокки

Русскоязычный полевой справочник для Minecraft **1.21.1 / Fabric**, без Java-кода. Версия аддона: **0.4.0**. Patchouli не нужен.

В выпуске Saltimbocca `0.1.18-pilot` книга и её зависимости сразу входят в клиентский и серверный архивы. В игре сложите обычную книгу и семена пшеницы.

## Отдельная установка в тестовый профиль 0.1.17-pilot

1. Возьмите копию профиля Saltimbocca на Java 21 с Fabric Loader **0.20.1** (пин сборки). Не обновляйте моды Let’s Do: раздел рассчитан на версии из [`pack/packwiz/mods`](../packwiz/mods). Для отдельного сервера используйте тот же набор обязательных модов и там, и на клиенте.
2. Добавьте [Hexalia 1.3.9 (7YCANuYC)](https://modrinth.com/mod/hexalia/version/7YCANuYC) и [Lavender 0.1.15+1.21 (gdB0WW0x)](https://modrinth.com/mod/lavender/version/gdB0WW0x): эти две версии не входят в Packwiz 0.1.17-pilot. Установите их зависимости, в том числе [oωo-lib](https://modrinth.com/mod/owo-lib) для Lavender (в пробном профиле `0.12.15.4+1.21`), а для Hexalia — Fabric API, Architectury API и GeckoLib (берите версии из Packwiz). Сохраните Let’s Do Foundation и остальные зависимости модов сборки.
3. Соберите JAR командой `bash pack/saltimbocca-guide/build.sh --jar-only` из корня репозитория. Положите [`dist/saltimbocca-guide.jar`](../../dist/saltimbocca-guide.jar) в `mods` тестового клиента и, если он есть, выделенного сервера. Замените старый JAR справочника, а не оставляйте оба.
4. Сложите **обычную книгу + семена пшеницы** в любом порядке или получите книгу командой оператора:

   ```mcfunction
   /give @s lavender:dynamic_book[lavender:book_id="saltimbocca:field_guide"]
   ```

   Откройте книгу ПКМ. Чтобы видеть открытую страницу в мире, переложите книгу во вторую руку.

Аддон требует Exposure 1.9.21 и 19 модулей Let’s Do, чьи ресурсы использует. **Unofficial Structures** необязателен: статья описывает находки в новых чанках, но не ссылается на ресурсы мода. EMI и его интеграция Let’s Do также необязательны для книги. Вне версий Packwiz справочник не проверялся.

## Что в книге

- **«Лавка травницы» — 9 статей, 45 страниц.** Сбор трав, смолы и соли; ступка, мутация, мази, настои и ауры; ритуальная площадка, природный и небесный ритуалы, призыв шёлковой моли; зачарованные растения и сок Waylock.
- **«Кухня и дорога» — 19 статей, 88 страниц.** Ферма и кухня (Farm & Charm, Corn Expansion, Bakery, Wok & Bowl); чай и напитки (HerbalBrews, Vinery, Brewery); сыр, копчение и сервировка (Meadow, Smoker, Candlelight); лагерь, рыбалка, заказы и поездки (Camping, Lili’s Lucky Lures, WilderNature, Beachparty, Unofficial Structures); природа, строительство и керамика (BloomingNature, Alpine Whispers, Hearth & Timber, Furniture, Lili’s Pottery).
- Плюс вступление, источники и страницы двух категорий. Это маршруты по основным ремёслам, а не каталог всех рецептов, аур, торговых предложений и вариантов декора.

Текст Hexalia написан по **Verdant Grimoire** (Astralya Studios), данным и механикам JAR 1.3.9. Для Let’s Do использована [официальная вики](https://lets-do.ch/wiki/); при расхождении за основу взяты рецепты, код и настройки закреплённых версий Saltimbocca. Серверные правки могут поменять рецепты и механику. Глава Exposure — сокращённый русский перевод [официальной вики Exposure](https://moddedmc.wiki/en/project/exposure/latest/docs), авторы — mortuusars и участники Exposure; перевод распространяется на условиях [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Рецепты сверены с Exposure 1.9.21.

## Сборка и PDF

Из корня репозитория:

```sh
bash pack/saltimbocca-guide/build.sh --jar-only    # только мод
bash pack/saltimbocca-guide/build.sh               # мод и PDF для чтения
bash pack/saltimbocca-guide/build.sh --screenshots # отдельный PDF из прежних игровых кадров
```

- Для JAR нужны Bash и `zip`. Для PDF — Pandoc и Chrome; для чтения также нужны `jq` и Perl. Укажите `CHROME=/путь/к/бинарнику`, если Chrome не в стандартном каталоге macOS.
- [`dist/saltimbocca-guide-preview.pdf`](../../dist/saltimbocca-guide-preview.pdf) — издание для чтения: все 28 статей, оглавление и внутренние ссылки. Значки заменены текстовыми подписями, сетки крафта — указателями с ID рецептов. Объём и разбивка страниц отличаются от игры.
- [`dist/saltimbocca-guide-screenshots.pdf`](../../dist/saltimbocca-guide-screenshots.pdf) — **архив старой пробной версии**, а не снимки этого кандидата. Для пересборки нужны восемь существующих файлов `saltimbocca-guide-recipes-*.png` в `dist` (точный список в `build.sh`). Команда не запускает Minecraft и не меняет исходные PNG.
- Статьи в `assets/saltimbocca/lavender/entries/field_guide/`: JSON-метаданные, Markdown и `;;;;;` между игровыми страницами. `<recipe;namespace:id>` используется для обычного крафта; для особых процессов даны шаги и значки. При добавлении статьи обновите порядок чтения в `build.sh`.

## Проверка

Требуется Python 3.11+. Подставьте локальные каталоги с **точно закреплёнными** JAR и путь к клиентскому JAR Minecraft 1.21.1 (в `--jars-dir` не должно быть других версий проверяемых модов):

```sh
python3 -B -m unittest discover -s pack/saltimbocca-guide
python3 -B pack/saltimbocca-guide/verify.py \
  --jars-dir /path/to/packwiz-mods --jars-dir /path/to/extra-mods \
  --vanilla-jar /path/to/minecraft-1.21.1-client.jar \
  --guide-jar dist/saltimbocca-guide.jar
```

Проверка сверяет хеши JAR модов, структуру книги, ссылки, модели предметов, состояния блоков, поддерживаемые рецепты и соответствие собранного архива исходникам. Это не проверка реестра, серверных переопределений или вёрстки в игре. Для игрового прогона: скрафтить и открыть книгу, проверить оглавление и переходы, переполнение страниц на разных масштабах GUI, иконки и карточки обоих разделов; пройти помол кости, чай в чайнике и хотя бы один обряд на тестовом мире.

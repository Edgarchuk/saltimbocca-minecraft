# Выпуск и автообновление Saltimbocca

Проверки GitHub Actions идут на PR и при пуше в `main`. Чтобы выпустить сборку, обновите `version` в `pack/selection.json` и `pack/lock.json`, пересоберите `pack/packwiz/` через `python3 pack/build.py` и закоммитьте изменения. Пуш тега `v<version>` на этот коммит публикует `.mrpack` и `-server.zip`. Версии с суффиксом публикуются как pre-release и также автоматически устанавливаются. Не двигайте уже выпущенные теги.

Сервер опрашивает публичные Releases примерно раз в две минуты без SSH-ключа, проверяет SHA-256 актива и размер/SHA-512 модов из lock. Он берёт самую новую версию, не откатывается на старую автоматически и ждёт минимум пять минут без активности игроков перед перезапуском. `v*` должен быть версией вида `v0.1.9-pilot`. Если проверка статуса не работает, сервер не перезапускается.

Версии JAR берутся из lock и из исходников Idle Pregen. Установка заменяет каталог `mods`, загрузчик и только файлы `config/`, пришедшие из `pack/overrides/server/` (плюс общие пресеты `config/`, если они появятся). Удаление файла из перечня ранее управляемых конфигов удалит и его установленную копию. Состояние Idle Pregen, `server.properties`, EULA, списки доступа, voicechat и мир остаются локальными.

## Установка на хосте

Предпосылки: Linux, systemd, Python 3.11+, curl, nftables, `iproute2`; отдельный пользователь `saltimbocca`; текущий сервер запускается как `saltimbocca.service` из `/srv/minecraft/saltimbocca/run` на TCP 25565 и UDP 24454. Нужен запас диска для копии всего `run/`. Не устанавливать эти units на сервер с другой сетевой схемой без адаптации и проверки.

```bash
sudo install -Dm644 pack/deploy/update.py /usr/local/lib/saltimbocca/update.py
sudo install -Dm644 pack/server/install.py /usr/local/lib/saltimbocca/install.py
sudo install -m644 pack/deploy/saltimbocca-{update.service,update.timer,recover.service} /etc/systemd/system/
sudo systemctl daemon-reload
sudo python3 /usr/local/lib/saltimbocca/update.py --baseline v0.1.8-pilot # подставить действительно установленную версию
sudo systemctl enable --now saltimbocca-recover.service saltimbocca-update.timer
```

Перед первым автообновлением проверьте установку и откат на отдельной копии экземпляра. На время проверки нового запуска отдельная таблица nftables блокирует новые внешние подключения к игре и голосу. При сбое предыдущий экземпляр (вместе со старым миром) возвращается из `deploy-state/previous`. После успеха предыдущая копия сохраняется до следующей установки. Это не замена внешним бэкапам.

```bash
sudo journalctl -u saltimbocca-update.service -n 100
sudo systemctl list-timers saltimbocca-update.timer
sudo systemctl disable --now saltimbocca-update.timer # Приостановить будущие проверки, не обрывая текущую установку
```

Не удаляйте `deploy-state/pending` вручную и не перезапускайте игровой сервис во время проверки нового запуска. Если предыдущая версия сама не поднимается, внешний доступ остаётся закрыт, а таймер повторяет восстановление. Неудачный тег нельзя автоматически переустановить: исправьте проблему новым релизом, не переиспользуя тег.

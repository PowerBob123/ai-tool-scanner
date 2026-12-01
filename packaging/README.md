# Упаковка и распространение

Готовые манифесты для популярных менеджеров пакетов Windows. Везде используется
последний релиз `AI-Tool-Scanner.exe` из GitHub Releases.

> ⚠️ В манифестах поле с контрольной суммой помечено как `TODO_SHA256`.
> После выпуска релиза замените его на реальный SHA-256 (см. ниже).

## Scoop

Манифест: [`scoop/ai-tool-scanner.json`](scoop/ai-tool-scanner.json)

**Установка из локального файла:**

```powershell
scoop install https://raw.githubusercontent.com/PowerBob123/ai-tool-scanner/main/packaging/scoop/ai-tool-scanner.json
```

**Либо через свой bucket** (создайте отдельный репозиторий-бакет и добавьте туда
этот файл):

```powershell
scoop bucket add mybucket https://github.com/<you>/<bucket>
scoop install ai-tool-scanner
```

## Chocolatey

Файлы: [`choco/`](choco/)

**Собрать и установить локально:**

```powershell
choco pack packaging/choco/ai-tool-scanner.nuspec
choco install ai-tool-scanner --source .
```

**Опубликовать на community.chocolatey.org** (нужен аккаунт и API-ключ):

```powershell
choco apikey --key <API_KEY> --source https://push.chocolatey.org/
choco push ai-tool-scanner.<version>.nupkg --source https://push.chocolatey.org/
```

## winget

Файлы: [`winget/manifests/p/PowerBob123/AIToolScanner/`](winget/manifests/p/PowerBob123/AIToolScanner/)

Публикация в winget делается через pull-request в репозиторий
[microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs):

1. Форкните `microsoft/winget-pkgs`.
2. Скопируйте папку `manifests/p/PowerBob123/AIToolScanner/<version>/` в
   `manifests/p/PowerBob123/AIToolScanner/` вашего форка.
3. Заполните реальный SHA-256 в `*.installer.yaml`.
4. Откройте pull-request.

Проверить манифест локально: `winget validate <папка-манифеста>`.

## Как получить SHA-256

```powershell
(Get-FileHash .\AI-Tool-Scanner.exe -Algorithm SHA256).Hash.ToLower()
```

## Подпись `.exe` (code signing)

Неподписанный `.exe` вызывает предупреждение SmartScreen («Windows защитила
ваш компьютер»). Чтобы его убрать, нужен **платный сертификат подписи кода**
(OV или EV, ~$70–300/год). После его получения добавьте шаг подписи в
`.github/workflows/build.yml` (пример есть в файле в виде комментария) и
задайте секреты `CODE_SIGN_PFX_BASE64` и `CODE_SIGN_PFX_PASSWORD`.

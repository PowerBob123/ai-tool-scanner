$ErrorActionPreference = 'Stop'

$toolsDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$exePath = Join-Path $toolsDir 'AI-Tool-Scanner.exe'

$packageArgs = @{
    packageName   = 'ai-tool-scanner'
    url           = 'https://github.com/PowerBob123/ai-tool-scanner/releases/download/v1.2.0/AI-Tool-Scanner.exe'
    checksum      = 'TODO_SHA256'
    checksumType  = 'sha256'
    FileFullPath  = $exePath
}

Get-ChocolateyWebFile @packageArgs

# Добавляем команду в shims (PATH)
Install-BinFile -Name 'ai-tool-scanner' -Path $exePath

# Ярлык в меню «Пуск»
$startMenu = [Environment]::GetFolderPath('Programs')
$shortcut = Join-Path $startMenu 'AI Tool Scanner.lnk'
Install-ChocolateyShortcut -ShortcutFilePath $shortcut -TargetPath $exePath

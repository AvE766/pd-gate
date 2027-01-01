# Установка PD Gate на Windows. Человек: двойной щелчок по «УСТАНОВИТЬ.cmd».
# Агент или скрипт (вопросов не задаёт, действует только по параметрам):
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Project proekt-1 -Models yes
# Повторный запуск безопасен: готовое не переделывается.
param(
    [string]$Project,                                                  # код первого проекта, латиницей
    [ValidateSet('ask', 'yes', 'no')][string]$Models = 'ask',          # модели для PDF, сканов и названий фирм
    [switch]$InstallPython,                                            # разрешение поставить Python через winget
    [string]$Python                                                    # свой python.exe, если программа его не нашла
)
Set-Location -LiteralPath $PSScriptRoot
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = 'utf-8'
$talk = [Environment]::UserInteractive -and -not [Console]::IsInputRedirected
$oldest, $newest = 10, 14                                              # под эти версии есть все библиотеки
$order = 13, 12, 14, 11, 10

function Say($text) { Write-Host "`n$text" }
function Stop-Here($text) { Say $text; exit 1 }
function Agree($text) { if (-not $talk) { return $false }; (Read-Host "`n$text [Д/н]") -notmatch '^\s*(н|n)' }

function Test-Python($exe, $before) {
    # путь к интерпретатору, если версия и разрядность подходят
    try { $out = & $exe @before -c "import sys,struct;print(sys.version_info[0],sys.version_info[1],struct.calcsize('P')*8,sys.executable,sep='|')" 2>$null } catch { return $null }
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    $v = ($out | Select-Object -Last 1) -split '\|'
    if ($v.Count -eq 4 -and $v[0] -eq '3' -and [int]$v[1] -ge $oldest -and [int]$v[1] -le $newest -and $v[2] -eq '64') { return $v[3] }
}

function Find-Python {
    if ($Python) { return Test-Python $Python @() }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($n in $order) { $p = Test-Python 'py' @("-3.$n"); if ($p) { return $p } }
    }
    foreach ($c in 'python', 'python3') {
        if (Get-Command $c -ErrorAction SilentlyContinue) { $p = Test-Python $c @(); if ($p) { return $p } }
    }
    foreach ($n in $order) {
        foreach ($dir in "$env:LOCALAPPDATA\Programs\Python\Python3$n", "$env:ProgramFiles\Python3$n") {
            if (Test-Path "$dir\python.exe") { $p = Test-Python "$dir\python.exe" @(); if ($p) { return $p } }
        }
    }
}

Say "PD Gate: установка в папку $PSScriptRoot"
$venv = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

# 1. Python и отдельное окружение программы
if (-not ((Test-Path -LiteralPath $venv) -and (Test-Python $venv @()))) {
    $found = Find-Python
    if (-not $found -and -not $Python) {
        Say "Подходящий Python не найден: нужен 3.$oldest – 3.$newest, 64-разрядный. Другие версии компьютера это не затронет."
        if ((Get-Command winget -ErrorAction SilentlyContinue) -and ($InstallPython -or (Agree "Поставить Python 3.13 сейчас? Только для вашей учётной записи, через winget (установщик от Microsoft)"))) {
            winget install -e --id Python.Python.3.13 --scope user
            $found = Find-Python
        }
    }
    if (-not $found) { Stop-Here "Поставьте Python 3.13 (64-bit): https://www.python.org/downloads/windows/ и запустите установку ещё раз. Самый новый Python с главной страницы может не подойти." }
    Say "Python: $found"
    & $found -m venv --clear .venv
    if ($LASTEXITCODE -ne 0) { Stop-Here "Не получилось создать окружение .venv. Проверьте, что программа распакована в обычную папку, куда можно писать." }
}

# 2. Библиотеки
Say "Ставлю библиотеки, это несколько минут..."
& $venv -m pip install -q --disable-pip-version-check wheel 2>$null      # без него pip пугает предупреждением
& $venv -m pip install -q --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { Stop-Here "Библиотеки не установились. Чаще всего это обрыв сети: запустите установку ещё раз. Не помогло: покажите этот текст ИИ-помощнику, личных данных в нём нет." }

# 3. Модели
if ($Models -eq 'yes' -or ($Models -eq 'ask' -and (Agree "Скачать модели для PDF, сканов, фото и названий фирм? Около 1 ГБ, один раз. Для Word, Excel и текста они не нужны"))) {
    & $venv get_models.py
    if ($LASTEXITCODE -ne 0) { Stop-Here "Модели не скачались. Запустите установку ещё раз: готовое повторно не качается." }
}

# 4. Папка для данных
if (-not $env:PDGATE_ROOT -and -not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'local.json'))) {
    $extra = @()
    if (Agree "Сделать на рабочем столе ярлык на папку с проектами?") { $extra = @('--shortcut') }
    & $venv gate.py setup @extra | Where-Object { $_ -notmatch '^Дальше:' }   # следующий шаг установщик делает сам
}

# 5. Первый проект
if (-not $Project -and $talk) {
    $Project = (Read-Host "`nКод первого проекта латиницей, без имени клиента (Enter: proekt-1)").Trim()
    if (-not $Project) { $Project = 'proekt-1' }
}
if ($Project) {
    & $venv gate.py new $Project
    if ($LASTEXITCODE -ne 0) { Stop-Here "Проект не создан, причина выше. Запустите установку ещё раз и введите другой код." }
    $folder = & $venv -c "import sys;from pdgate import gate;print(gate.client_dir(sys.argv[1]))" $Project
    Say "Готово. Папка проекта: $folder"
    Write-Host "Дальше: положите файлы в 1_in и дважды нажмите «СПРЯТАТЬ»."
    if ($talk) { Start-Process explorer.exe -ArgumentList "`"$folder`"" }
} else {
    Say "Готово. Новый проект: .venv\Scripts\python gate.py new proekt-1"
}
exit 0

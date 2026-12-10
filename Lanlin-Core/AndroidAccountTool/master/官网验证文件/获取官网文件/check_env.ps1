# 环境检测入口（由 check_env.bat 调用）：找不到 Python 时询问是否自动安装，然后运行 check_env.py。
# 本文件必须保存为 UTF-8 with BOM，否则 Windows PowerShell 5.1 会把中文读成乱码。
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)

$ProgressPreference = 'SilentlyContinue'
Set-Location -LiteralPath $PSScriptRoot
if (-not $Rest) { $Rest = @() }

$PyVersion = '3.12.10'
$MinVersion = 309
$InstallerUrls = @(
    "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-amd64.exe",
    "https://registry.npmmirror.com/-/binary/python/$PyVersion/python-$PyVersion-amd64.exe",
    "https://mirrors.huaweicloud.com/python/$PyVersion/python-$PyVersion-amd64.exe"
)

function Test-Python([string[]]$Cmd) {
    $exe = $Cmd[0]
    $pre = @($Cmd | Select-Object -Skip 1)
    try {
        $out = & $exe @pre -c "import sys;print(sys.version_info[0]*100+sys.version_info[1])" 2>$null |
            Select-Object -Last 1
        return ($LASTEXITCODE -eq 0 -and [int]$out -ge $MinVersion)
    } catch {
        return $false
    }
}

# 除 PATH 外也扫描默认安装目录，覆盖「装了但没勾 Add to PATH」的情况
function Find-Python {
    $cands = @()
    if (Get-Command py -ErrorAction SilentlyContinue) { $cands += , @('py', '-3') }
    if (Get-Command python -ErrorAction SilentlyContinue) { $cands += , @('python') }
    $roots = @("$env:LOCALAPPDATA\Programs\Python", $env:ProgramFiles, ${env:ProgramFiles(x86)})
    foreach ($root in $roots) {
        if (-not $root -or -not (Test-Path -LiteralPath $root)) { continue }
        foreach ($dir in Get-ChildItem -LiteralPath $root -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue) {
            $exe = Join-Path $dir.FullName 'python.exe'
            if (Test-Path -LiteralPath $exe) { $cands += , @($exe) }
        }
    }
    foreach ($c in $cands) {
        if (Test-Python $c) { return , $c }
    }
    return $null
}

function Install-Python {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $file = Join-Path $env:TEMP "python-$PyVersion-amd64.exe"
    foreach ($url in $InstallerUrls) {
        Write-Host "正在下载 Python 安装包: $url"
        try {
            Invoke-WebRequest -Uri $url -OutFile $file -UseBasicParsing -TimeoutSec 600
        } catch {
            Write-Host "  下载失败: $($_.Exception.Message)" -ForegroundColor Yellow
            continue
        }
        $sig = Get-AuthenticodeSignature -FilePath $file
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
            Write-Host '  安装包签名校验未通过，换下一个下载地址' -ForegroundColor Yellow
            Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue
            continue
        }
        Write-Host '正在安装 Python（约 1~3 分钟，请勿关闭窗口）...'
        $proc = Start-Process -FilePath $file -Wait -PassThru -ArgumentList @(
            '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_test=0',
            'Include_launcher=1', 'InstallLauncherAllUsers=0'
        )
        Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue
        if ($proc.ExitCode -eq 0) { return $true }
        Write-Host "  安装程序失败，退出码 $($proc.ExitCode)" -ForegroundColor Yellow
        break
    }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host '改用 winget 安装 Python...'
        winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -eq 0) { return $true }
    }
    return $false
}

$py = Find-Python
if (-not $py) {
    Write-Host '[失败] 未检测到 Python 3.9 或更高版本' -ForegroundColor Red
    $ans = Read-Host "是否现在自动安装 Python $PyVersion？(Y/N，直接回车=Y)"
    if ($ans -and $ans -notmatch '^(y|yes|是)$') {
        Write-Host '已取消。也可以手动安装: https://www.python.org/downloads/windows/'
        Write-Host '手动安装时务必勾选 "Add python.exe to PATH"。'
        exit 1
    }
    if (-not (Install-Python)) {
        Write-Host '[失败] Python 自动安装失败，请检查网络，或手动安装: https://www.python.org/downloads/windows/' -ForegroundColor Red
        exit 1
    }
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $py = Find-Python
    if (-not $py) {
        Write-Host '[失败] 安装完成但仍找不到 Python，请关闭窗口后重新双击 check_env.bat' -ForegroundColor Red
        exit 1
    }
    Write-Host '[OK] Python 安装完成' -ForegroundColor Green
    Write-Host ''
}

$exe = $py[0]
$pre = @($py | Select-Object -Skip 1)
& $exe @pre check_env.py @Rest
exit $LASTEXITCODE

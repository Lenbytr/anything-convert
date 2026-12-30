& {
    $Repo = "Lenbytr/anything-convert"
    $Version = "latest"
    $InstallDir = Join-Path $env:LOCALAPPDATA "Programs\AnythingConvert"

    $ErrorActionPreference = "Stop"
    $ProgressPreference = "SilentlyContinue"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

    Write-Host "Descargando Anything Convert desde GitHub ($Repo)..." -ForegroundColor Cyan

    $apiUrl = if ($Version -eq "latest") {
        "https://api.github.com/repos/$Repo/releases/latest"
    } else {
        "https://api.github.com/repos/$Repo/releases/tags/$Version"
    }

    $release = Invoke-RestMethod -Uri $apiUrl -Headers @{ "User-Agent" = "AnythingConvert-Installer" }
    $asset = $release.assets | Where-Object { $_.name -match "^AnythingConvert-.*-win64\.zip$" } | Select-Object -First 1
    $shaAsset = $release.assets | Where-Object { $_.name -eq ($asset.name + ".sha256") } | Select-Object -First 1

    if (-not $asset) {
        throw "No se encontro el archivo ZIP de Windows en el release $($release.tag_name)."
    }

    $tmpZip = Join-Path $env:TEMP $asset.name
    $tmpSha = Join-Path $env:TEMP ($asset.name + ".sha256")
    $tmpExtract = Join-Path $env:TEMP ("AnythingConvert_extract_" + [guid]::NewGuid().ToString("N"))

    try {
        Write-Host ("Descargando {0} ({1:N1} MB)..." -f $asset.name, ($asset.size / 1MB)) -ForegroundColor Cyan
        if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
            & curl.exe -fL --progress-bar -o $tmpZip $asset.browser_download_url
            if ($LASTEXITCODE -ne 0) {
                throw "Error descargando el archivo con curl.exe (codigo $LASTEXITCODE)."
            }
        } else {
            Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $tmpZip -UseBasicParsing
        }

        if ($shaAsset) {
            Write-Host "Verificando integridad SHA256..." -ForegroundColor Cyan
            Invoke-WebRequest -Uri $shaAsset.browser_download_url -OutFile $tmpSha -UseBasicParsing
            $expected = ((Get-Content $tmpSha -Raw).Trim() -split "\s+")[0].ToUpper()
            $actual = (Get-FileHash -Path $tmpZip -Algorithm SHA256).Hash.ToUpper()
            if ($expected -and $actual -ne $expected) {
                throw "SHA256 no coincide! Esperado: $expected | Actual: $actual"
            }
            Write-Host "[OK] SHA256 verificado." -ForegroundColor Green
        }

        Write-Host "Extrayendo en $InstallDir..." -ForegroundColor Cyan
        Expand-Archive -Path $tmpZip -DestinationPath $tmpExtract -Force

        if (Test-Path $InstallDir) {
            Get-Process -Name "AnythingConvert" -ErrorAction SilentlyContinue | Stop-Process -Force
            Remove-Item $InstallDir -Recurse -Force
        }

        $sourceFolder = Join-Path $tmpExtract "AnythingConvert"
        if (-not (Test-Path $sourceFolder)) {
            $sourceFolder = $tmpExtract
        }
        New-Item -ItemType Directory -Path (Split-Path $InstallDir -Parent) -Force | Out-Null
        Move-Item -Path $sourceFolder -Destination $InstallDir -Force

        $binDir = Join-Path $InstallDir "bin"
        New-Item -ItemType Directory -Path $binDir -Force | Out-Null
        $exePath = Join-Path $InstallDir "AnythingConvert.exe"
        $shimPath = Join-Path $binDir "anythingconvert.cmd"
        Set-Content -Path $shimPath -Value "@echo off`r`n`"$exePath`" %*`r`n" -Encoding ASCII

        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $segments = @()
        if ($userPath) { $segments = $userPath -split ";" | Where-Object { $_ } }
        if ($segments -notcontains $binDir) {
            $newPath = ($segments + $binDir) -join ";"
            [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
        }

        $desktop = [Environment]::GetFolderPath("Desktop")
        $shortcutPath = Join-Path $desktop "Anything Convert.lnk"
        $ws = New-Object -ComObject WScript.Shell
        $s = $ws.CreateShortcut($shortcutPath)
        $s.TargetPath = $exePath
        $s.WorkingDirectory = $InstallDir
        $s.IconLocation = "$exePath,0"
        $s.Description = "Anything Convert: convierte imagen, video, audio, documentos y comprimidos"
        $s.Save()

        Write-Host ""
        Write-Host "[OK] Anything Convert $($release.tag_name) instalado en: $InstallDir" -ForegroundColor Green
        Write-Host "     Acceso directo creado en tu Escritorio." -ForegroundColor Green
        Write-Host "     Comando disponible en nuevas terminales: anythingconvert" -ForegroundColor Green
    } finally {
        if (Test-Path $tmpZip) { Remove-Item $tmpZip -Force -ErrorAction SilentlyContinue }
        if (Test-Path $tmpSha) { Remove-Item $tmpSha -Force -ErrorAction SilentlyContinue }
        if (Test-Path $tmpExtract) { Remove-Item $tmpExtract -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

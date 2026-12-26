# Sign a MacroDeck artifact so Windows trusts it.
#
#   powershell -ExecutionPolicy Bypass -File packaging\sign_windows.ps1 -Path dist\MacroDeck\MacroDeck.exe
#   powershell -ExecutionPolicy Bypass -File packaging\sign_windows.ps1 -Path <file> -Thumbprint <sha1>
#   powershell -ExecutionPolicy Bypass -File packaging\sign_windows.ps1 -Path <file> -Pfx <file.pfx> -PfxPassword <pw>
#
# Signing is what stops SmartScreen warning on first run, but it needs a
# certificate this repository cannot supply:
#
#   OV certificate   trusted immediately, reputation builds with download volume
#   EV certificate   trusted immediately and keeps reputation across releases
#
# Both are bought from a CA (DigiCert, Sectigo, SSL.com, ...) and require
# identity verification, so there is no way to self-sign into SmartScreen trust.
# A self-signed certificate only helps on machines that already trust it.
#
# Without -Thumbprint or -Pfx the script reports what is missing and exits 3, so
# a build can call it unconditionally and still succeed unsigned.

param(
    [Parameter(Mandatory = $true)][string]$Path,
    [string]$Thumbprint,
    [string]$Pfx,
    [string]$PfxPassword,
    [string]$TimestampUrl = "http://timestamp.digicert.com",
    # Azure Trusted Signing: no certificate file, no USB token.
    [string]$Endpoint,
    [string]$AccountName,
    [string]$ProfileName,
    [string]$Dlib
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $Path)) {
    throw "not found: $Path"
}

function Find-SignTool {
    $onPath = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }

    $roots = @(
        "${env:ProgramFiles(x86)}\Windows Kits\10\bin",
        "$env:ProgramFiles\Windows Kits\10\bin"
    )
    foreach ($root in $roots) {
        if (-not (Test-Path $root)) { continue }
        $found = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            ForEach-Object { Join-Path $_.FullName "x64\signtool.exe" } |
            Where-Object { Test-Path $_ } |
            Select-Object -First 1
        if ($found) { return $found }
    }

    # The BuildTools NuGet package carries signtool without the full SDK.
    $nuget = @(
        "C:\signtools\pkg\bin",
        "C:\c\signtools\pkg\bin",
        "$env:LOCALAPPDATA\signtools\pkg\bin"
    )
    foreach ($root in $nuget) {
        if (-not (Test-Path $root)) { continue }
        $found = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            ForEach-Object { Join-Path $_.FullName "x64\signtool.exe" } |
            Where-Object { Test-Path $_ } |
            Select-Object -First 1
        if ($found) { return $found }
    }
    return $null
}

$signtool = Find-SignTool
if (-not $signtool) {
    Write-Host "signtool.exe not found: install the Windows SDK signing tools"
    exit 3
}

if ($Pfx) {
    if (-not (Test-Path $Pfx)) { throw "pfx not found: $Pfx" }
    $signArgs = @("sign", "/fd", "SHA256", "/f", $Pfx)
    if ($PfxPassword) { $signArgs += @("/p", $PfxPassword) }
} elseif ($Endpoint -and $AccountName -and $ProfileName) {
    # Azure Trusted Signing: signtool calls a dlib that talks to the service, so
    # there is no certificate file and no hardware token. Authentication comes
    # from the ambient Azure credential (az login locally, federated OIDC in CI).
    if (-not $Dlib) {
        $candidates = @(
            "$env:LOCALAPPDATA\Microsoft\MicrosoftTrustedSigningClientTools\Azure.CodeSigning.Dlib.dll",
            "${env:ProgramFiles}\Microsoft Trusted Signing Client Tools\Azure.CodeSigning.Dlib.dll"
        )
        foreach ($candidate in $candidates) {
            if (Test-Path $candidate) { $Dlib = $candidate; break }
        }
    }
    if (-not $Dlib -or -not (Test-Path $Dlib)) {
        Write-Host "Azure.CodeSigning.Dlib.dll not found; install the Trusted Signing client tools"
        exit 3
    }

    $metadata = Join-Path ([System.IO.Path]::GetTempPath()) "macrodeck-signing.json"
    @{
        Endpoint               = $Endpoint
        CodeSigningAccountName = $AccountName
        CertificateProfileName = $ProfileName
    } | ConvertTo-Json | Set-Content -Path $metadata -Encoding utf8

    $signArgs = @(
        "sign", "/fd", "SHA256",
        "/tr", "http://timestamp.acs.microsoft.com", "/td", "SHA256",
        "/dlib", $Dlib, "/dmdf", $metadata
    )
} elseif ($Thumbprint) {
    $signArgs = @("sign", "/fd", "SHA256", "/sha1", $Thumbprint)
} else {
    $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $cert) {
        Write-Host "no code-signing certificate available; leaving $Path unsigned"
        Write-Host "see the header of this script for what is required"
        exit 3
    }
    Write-Host "using certificate: $($cert.Subject)"
    $signArgs = @("sign", "/fd", "SHA256", "/sha1", $cert.Thumbprint)
}

# Trusted Signing already carries its own /tr, so only add one for the other modes.
if (-not ($Endpoint -and $AccountName -and $ProfileName)) {
    $signArgs += @("/tr", $TimestampUrl, "/td", "SHA256")
}
$signArgs += $Path

Write-Host "==> signing $Path"
& $signtool @signArgs
if ($LASTEXITCODE -ne 0) {
    throw "signtool failed with exit code $LASTEXITCODE"
}

& $signtool verify /pa /v $Path | Select-Object -Last 3
if ($LASTEXITCODE -ne 0) {
    Write-Host "==> signed, but verification failed: the certificate chain is not trusted"
    Write-Host "    a self-signed certificate only verifies on machines that trust it"
    exit 4
}
Write-Host "==> signed and verified: $Path"

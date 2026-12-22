param(
    [ValidateRange(1, 1000)]
    [int]$Count = 1000,
    [string]$OutputPath = (Join-Path $PSScriptRoot ("license-pool-{0}.csv" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [string]$PrivateKeyPath = (Join-Path $PSScriptRoot 'license-private.xml')
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $PrivateKeyPath -PathType Leaf)) {
    throw "Signing key not found: $PrivateKeyPath"
}

$rsa = [System.Security.Cryptography.RSACryptoServiceProvider]::new()
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rows = [System.Collections.Generic.List[object]]::new()
$seen = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
try {
    $rsa.FromXmlString([System.IO.File]::ReadAllText($PrivateKeyPath))
    $lastDeviceNumber = 0
    Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'license-pool-*.csv' -File | ForEach-Object {
        foreach ($existing in (Import-Csv -LiteralPath $_.FullName)) {
            if ($existing.SystemId) { [void]$seen.Add($existing.SystemId) }
            $parsedNumber = 0
            if ([int]::TryParse($existing.DeviceNumber, [ref]$parsedNumber)) {
                $lastDeviceNumber = [Math]::Max($lastDeviceNumber, $parsedNumber)
            }
        }
    }
    if (($lastDeviceNumber + $Count) -gt 999999) {
        throw 'The six digit Device Number range is exhausted.'
    }
    while ($rows.Count -lt $Count) {
        $randomBytes = New-Object byte[] 12
        $rng.GetBytes($randomBytes)
        $systemId = 'VF-' + ([BitConverter]::ToString($randomBytes)).Replace('-', '')
        if (-not $seen.Add($systemId)) { continue }

        $deviceNumber = '{0:D6}' -f ($lastDeviceNumber + $rows.Count + 1)
        $payload = [System.Text.Encoding]::ASCII.GetBytes("VERIFORM-LICENSE|2|$systemId|$deviceNumber")
        $signature = $rsa.SignData(
            $payload,
            [System.Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256')
        )
        $rows.Add([PSCustomObject]@{
            SystemId = $systemId
            DeviceNumber = $deviceNumber
            LicenseCode = [Convert]::ToBase64String($signature)
            Status = 'AVAILABLE'
        })
    }
    $parent = Split-Path -Parent $OutputPath
    if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    $rows | Export-Csv -LiteralPath $OutputPath -NoTypeInformation -Encoding UTF8
    Write-Output "Generated $Count license pairs: $OutputPath"
}
finally {
    $rng.Dispose()
    $rsa.Dispose()
}


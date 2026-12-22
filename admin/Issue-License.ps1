param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^VF-[A-F0-9]{24}$')]
    [string]$SystemId,
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9]{6}$')]
    [string]$DeviceNumber,
    [string]$PrivateKeyPath = (Join-Path $PSScriptRoot 'license-private.xml')
)

if (-not (Test-Path -LiteralPath $PrivateKeyPath -PathType Leaf)) {
    throw "Signing key not found: $PrivateKeyPath"
}

$rsa = [System.Security.Cryptography.RSACryptoServiceProvider]::new()
try {
    $rsa.FromXmlString([System.IO.File]::ReadAllText($PrivateKeyPath))
    $payload = [System.Text.Encoding]::ASCII.GetBytes("VERIFORM-LICENSE|2|$SystemId|$DeviceNumber")
    $signature = $rsa.SignData(
        $payload,
        [System.Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256')
    )
    [Console]::WriteLine([Convert]::ToBase64String($signature))
}
finally {
    $rsa.Dispose()
}

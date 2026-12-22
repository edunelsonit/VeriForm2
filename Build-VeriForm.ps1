$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$pyinstaller = Join-Path $projectRoot 'venv\Scripts\pyinstaller.exe'
$database = Join-Path $projectRoot 'W_A_E_C_D_a_t_a_b_a_s_e.cnt'

& $pyinstaller --noconfirm --clean --onefile --windowed --collect-all customtkinter --collect-all PIL --hidden-import PIL.ImageTk --name Veriform (Join-Path $projectRoot 'Veriform.py')
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
Copy-Item -LiteralPath $database -Destination (Join-Path $projectRoot 'dist\W_A_E_C_D_a_t_a_b_a_s_e.cnt') -Force
& (Join-Path $projectRoot 'admin\Generate-License-Pool.ps1') -Count 1000
if ($LASTEXITCODE -ne 0) { throw "License-pool generation failed with exit code $LASTEXITCODE" }
Write-Output 'Build complete. The private license inventory is in admin and is not part of dist.'

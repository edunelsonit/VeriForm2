# VeriForm

VeriForm is a Windows desktop app for editing candidate biodata, viewing Entries, filtering by centre, and exporting TXT and PDF rosters.

## Run on a Windows PC without Python

Copy the complete `dist` folder to the Windows PC. Keep the executable and database together, then run this in PowerShell from the folder containing `Veriform.exe`:

```powershell
.\Veriform.exe
```

Or double-click `Veriform.exe` in File Explorer. Python, pip, and separately installed app packages are not needed on the target PC. `W_A_E_C_D_a_t_a_b_a_s_e.cnt` must remain beside the executable; the app reads and updates this database. Make a backup before editing candidate records.

## Build the executable

Build on a Windows development PC that has Python and the project build environment available. The resulting `dist` folder is the portable app package; the target PC does not need those build tools.

```powershell
.\venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --collect-all customtkinter --collect-all PIL --hidden-import PIL.ImageTk --name Veriform Veriform.py
Copy-Item -LiteralPath W_A_E_C_D_a_t_a_b_a_s_e.cnt -Destination dist\W_A_E_C_D_a_t_a_b_a_s_e.cnt -Force
```

The executable is written to `dist\Veriform.exe`. PyInstaller bundles the Python runtime and required application packages into it.


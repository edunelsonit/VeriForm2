# VeriForm

VeriForm is a Windows desktop app for candidate biodata and centre roster management.

## First run and license activation

On first launch, VeriForm opens an activation window showing the PC's System ID. Copy or send that ID to the administrator to request a matching license code. Paste the returned code in the activation box and select **Activate**. A code issued for another PC will not work.

The activation is saved at `%LOCALAPPDATA%\Nelsonict\VeriForm\license.json` and checked each time the app starts. Activation works offline. Request a new code after reinstalling Windows or replacing the PC.

## Navigate the app

Only the current task window stays visible. Opening **Update Student Data** hides the main menu; **Back to Main Menu** or the window close button returns to it. Opening the Entries viewer hides the biodata editor or main menu; use **Back** or close the viewer to return to the previous window.

## Run on a Windows PC

Copy the complete `dist` folder to the Windows PC. Keep `Veriform.exe` and `W_A_E_C_D_a_t_a_b_a_s_e.cnt` together, then run this in PowerShell from that folder:

```powershell
.\Veriform.exe
```

Or double-click `Veriform.exe`. Python and separately installed app packages are not required on the target PC.

## Issue a license as administrator

Keep `admin\license-private.xml` secure and do not send it with the app. It is excluded from Git and must never be placed in `dist`. After receiving a System ID, run this in PowerShell:

```powershell
.\admin\Issue-License.ps1 -SystemId VF-0123456789ABCDEF01234567
```

Replace the sample ID with the user's complete System ID and send the resulting code to that user. The matching public key is built into VeriForm.

## Build the Windows executable

Build on a Windows development PC with the project build environment. The target PC only needs the files in `dist`.

```powershell
.\venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --windowed --collect-all customtkinter --collect-all PIL --hidden-import PIL.ImageTk --name Veriform Veriform.py
Copy-Item -LiteralPath W_A_E_C_D_a_t_a_b_a_s_e.cnt -Destination dist\W_A_E_C_D_a_t_a_b_a_s_e.cnt -Force
```

PyInstaller bundles the Python runtime and required app packages in `dist\Veriform.exe`. Keep the administrator private key out of the distribution folder.

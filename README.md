# VeriForm

VeriForm is a Windows desktop app for candidate biodata and centre roster management.

## Activate VeriForm

The build creates 1,000 unique license records in a private admin inventory CSV. Each row contains a random System ID, a unique six digit Device Number, and a signed license code mapped to both values. The Device Number is assigned automatically from the unused number range. Give one complete row to each user; the app rejects a code entered with a different System ID or Device Number.

On first launch, enter the three values in the activation window. The app saves the activation at `%LOCALAPPDATA%\Nelsonict\VeriForm\license.json` and checks it at startup. Keep the inventory private and update each row's `Status` after distribution. IDs and Device Numbers are unique in the admin inventory. Because activation is offline, a user can still copy a valid three value pair to another PC; preventing that requires online activation.

## Run on a Windows PC

Copy the complete `dist` folder to the Windows PC. Keep `Veriform.exe` and `W_A_E_C_D_a_t_a_b_a_s_e.cnt` together, then run this in PowerShell from that folder:

```powershell
.\Veriform.exe
```

Or double-click `Veriform.exe`. Python and separately installed app packages are not needed on the target PC.

## App navigation

Only the current task window stays visible. Opening **Update Student Data** hides the main menu; **Back to Main Menu** or closing the window returns to it. Opening the Entries viewer hides the previous window; **Back** or closing the viewer returns to that window.

## Build and create the admin license pool

Run this on the Windows build PC. It builds the standalone executable, copies the database beside it, and creates a timestamped 1,000-record inventory under `admin`. Device Numbers continue from previous generated inventories to avoid reusing assigned numbers.

```powershell
.\Build-VeriForm.ps1
```

The destination PC only needs the files in `dist`. The admin inventory and `admin\license-private.xml` stay out of `dist`. Protect the private XML signing key.

To create another inventory without rebuilding the app:

```powershell
.\admin\Generate-License-Pool.ps1 -Count 1000
```

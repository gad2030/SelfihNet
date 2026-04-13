# SelfishNetV3

## Control your internet bandwidth with SelfishNet v3.
[Currently in development]

Requirements:
- You need to have a packet capture driver installed (**Npcap recommended**, WinPcap is legacy).
- Run as **Administrator** (required for driver access / ARP operations).
- Your network adapter must support the required capture features.

Current Functions:
- Mac Spoofing.
- See how many devices are connected to your network.
- Check the IP's and Mac addresses of the devices on your network.
- Easily control the internet bandwidth of each device connected to your network.
- Block devices from your network.

## Desktop app setup (Windows)

This project is already a **Windows desktop app** (WinForms). To “convert to desktop”, you just build the `.exe` and (optionally) package it with an installer.

### Prerequisites
- **Visual Studio (recommended)**: Visual Studio 2022/2019 with **.NET desktop development** workload.
- **.NET Framework 3.5**: this project targets **.NET 3.5** (Windows Features → enable “.NET Framework 3.5”).
- **Npcap**: install Npcap in **WinPcap API-compatible mode** so the included capture library can work.
  - During installation, check: **“Install Npcap in WinPcap API-compatible Mode”**.

### Build (Visual Studio)
- Open `SelfishNetv3.sln`
- Select configuration:
  - **Debug | x86** (most compatible), or **Release | x86**
- Build the solution
- Output executable will be under:
  - `SelfishNetV3\bin\x86\Debug\` (Debug)
  - `SelfishNetV3\bin\x86\Release\` (Release)

### Run
- Right click the `.exe` → **Run as administrator**
- Pick the correct network adapter when prompted

### Create a desktop shortcut
- Navigate to the built `.exe`
- Right click → **Send to → Desktop (create shortcut)**
- Optional: shortcut → Properties → Advanced → check **Run as administrator**

### Package as an installer (optional)
If you want a proper “setup.exe / installer” for company deployment:
- **Inno Setup** or **NSIS** are simple options for WinForms apps.
- Your installer should:
  - Install/copy the built app files to `Program Files`
  - Create a desktop/start-menu shortcut
  - Optionally prompt to install **Npcap** (or link to your internal software center package)

## CSV import/export (devices)
In the ARP/Discovery screen, use the **CSV** dropdown to:
- **Export devices (CSV)**
- **Import devices (CSV)**

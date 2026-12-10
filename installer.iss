; Skrip Inno Setup: membuat installer\AbsensiGuru-Setup.exe dari folder dist\AbsensiGuru (jalankan bangun_windows.bat lebih dulu).
; Bahasa penginstal memakai bawaan Inno Setup (Inggris); bahasa Indonesia tidak termasuk instalasi bawaan.
[Setup]
AppId=AbsensiGuru-Desktop
AppName=Absensi Guru
AppVersion=1.1.0
DefaultDirName={autopf}\Absensi Guru
DefaultGroupName=Absensi Guru
OutputDir=installer
OutputBaseFilename=AbsensiGuru-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Buat pintasan di Desktop"; Flags: unchecked

[Files]
Source: "dist\AbsensiGuru\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Absensi Guru"; Filename: "{app}\AbsensiGuru.exe"
Name: "{autodesktop}\Absensi Guru"; Filename: "{app}\AbsensiGuru.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AbsensiGuru.exe"; Description: "Jalankan Absensi Guru"; Flags: nowait postinstall skipifsilent
Filename: "{app}\AbsensiGuru.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent

; Data pengguna (Dokumen\AbsensiGuru) sengaja TIDAK dihapus saat program dihapus atau diperbarui.

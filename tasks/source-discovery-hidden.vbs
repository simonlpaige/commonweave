' Silent launcher for Commonweave source-discovery (runs every 5 min)
' windowStyle=0 (hidden), bWaitForCompletion=True (Task Scheduler tracks completion)
' Added 2026-05-19: suppress visible PowerShell window on desktop.
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = "C:\Users\simon\.openclaw\workspace\commonweave"
sh.Run """C:\Program Files\PowerShell\7\pwsh.exe"" -NonInteractive -NoProfile -File ""C:\Users\simon\.openclaw\workspace\commonweave\tasks\commonweave-source-discovery.ps1""", 0, True

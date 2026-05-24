# Commonweave source discovery loop - runs every 5 min via Task Scheduler
# Added 2026-05-17
Set-Location "C:\Users\simon\.openclaw\workspace\commonweave"
& node tools/source-discovery-loop.js 2>&1 | Out-File -Append "C:\Users\simon\.openclaw\workspace\commonweave\data\source-discovery-task.log" -Encoding utf8

# Commonweave queue drainer - runs every 2 min via Task Scheduler
# Added 2026-05-17
Set-Location "C:\Users\simon\.openclaw\workspace\commonweave"
& python tools/drip-inserter.py --apply --once --rate 30 --max-inserts 60 2>&1 | Out-File -Append "C:\Users\simon\.openclaw\workspace\commonweave\data\drip-inserter-task.log" -Encoding utf8

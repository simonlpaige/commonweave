# Commonweave Wikidata ingest - runs every 4 hours via Task Scheduler
# Added 2026-05-17
Set-Location "C:\Users\simon\.openclaw\workspace\commonweave"
& node tools/better-ingest-agent.js --apply --max-countries 8 --max-inserts 300 --sleep-ms 2000 2>&1 | Out-File -Append "C:\Users\simon\.openclaw\workspace\commonweave\data\wikidata-ingest-task.log" -Encoding utf8

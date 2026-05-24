import re, sys
sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)
with open('tools/country-broad-scraper.py', encoding='utf-8') as f:
    content = f.read()
idx = content.find("'hy':")
print(repr(content[idx:idx+150]))

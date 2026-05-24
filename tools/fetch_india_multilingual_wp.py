#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fetch Indian cooperative organizations from multilingual Wikipedia categories.
Known categories with actual cooperative organizations across Indian language Wikipedias.
"""
import urllib.request, urllib.parse, json, sqlite3, time, hashlib, os, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'commonweave_directory.db')
UA = 'CommonweaveIngest/1.0 (https://commonweave.earth; research)'
APPLY = '--apply' in __import__('sys').argv

CATEGORIES = [
    ('hi', 'सहकारिता', 'cooperatives', 'cooperative'),
    ('hi', 'भारतीय सहकारी समितियाँ', 'cooperatives', 'cooperative'),
    ('hi', 'भारत के श्रमिक संघ', 'democratic_sovereignty', 'labor_union'),
    ('hi', 'भारत की महिला स्वयं सहायता समूह', 'cooperatives', 'mutual_aid'),
    ('ml', 'സഹകരണസംഘം', 'cooperatives', 'cooperative'),
    ('ml', 'കേരളത്തിലെ സഹകരണ സ്ഥാപനങ്ങൾ', 'cooperatives', 'cooperative'),
    ('ml', 'ഊരാളുങ്കൽ ലേബർ കോൺട്രാക്ട് സഹകരണ സൊസൈറ്റി', 'cooperatives', 'worker_cooperative'),
    ('mr', 'सहकारी संस्था', 'cooperatives', 'cooperative'),
    ('mr', 'महाराष्ट्रातील सहकारी संस्था', 'cooperatives', 'cooperative'),
    ('mr', 'भारतातील सहकारी चळवळ', 'cooperatives', 'cooperative'),
    ('ta', 'தமிழ்நாடு கூட்டுறவு சங்கங்கள்', 'cooperatives', 'cooperative'),
    ('ta', 'கூட்டுறவு சங்கங்கள்', 'cooperatives', 'cooperative'),
    ('bn', 'সমবায় সমিতি', 'cooperatives', 'cooperative'),
    ('bn', 'ভারতের সমবায় সংস্থা', 'cooperatives', 'cooperative'),
    ('kn', 'ಸಹಕಾರ ಸಂಸ್ಥೆಗಳು', 'cooperatives', 'cooperative'),
    ('kn', 'ಕರ್ನಾಟಕದ ಸಹಕಾರ ಸಂಘಗಳು', 'cooperatives', 'cooperative'),
    ('gu', 'ભારતની સહકારી સંસ્થાઓ', 'cooperatives', 'cooperative'),
    ('gu', 'ગુજરાતની સહકારી સંસ્થા', 'cooperatives', 'cooperative'),
    ('pa', 'ਭਾਰਤੀ ਸਹਿਕਾਰੀ ਸੁਸਾਇਟੀਆਂ', 'cooperatives', 'cooperative'),
    ('te', 'సహకార సంఘాలు', 'cooperatives', 'cooperative'),
    ('or', 'ଭାରତୀୟ ସହକାରୀ', 'cooperatives', 'cooperative'),
]

def fetch_category(lang, cat):
    url = 'https://{}.wikipedia.org/w/api.php'.format(lang)
    params = urllib.parse.urlencode({
        'action': 'query', 'list': 'categorymembers',
        'cmtitle': 'Category:' + cat, 'cmlimit': '200',
        'cmtype': 'page', 'format': 'json'
    })
    req = urllib.request.Request(url + '?' + params, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
            return data.get('query', {}).get('categorymembers', [])
    except Exception as e:
        print('  ERROR', lang, cat[:30], str(e)[:60])
        return []

def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT lower(name) FROM organizations WHERE country_code='IN'")
    existing = {row[0] for row in c.fetchall()}
    print('Mode:', 'APPLY' if APPLY else 'DRY-RUN')
    print('India orgs before:', len(existing))

    inserted = skipped = 0
    for lang, cat, framework, model in CATEGORIES:
        members = fetch_category(lang, cat)
        if not members:
            continue
        new_count = 0
        for m in members:
            title = m.get('title', '').strip()
            if not title or title.startswith('Category:') or title.startswith('File:') or title.startswith('Talk:'):
                continue
            if title.lower() in existing:
                skipped += 1
                continue
            if APPLY:
                c.execute(
                    'INSERT INTO organizations (name, description, country, country_code, framework_area, model_type, source, legibility) VALUES (?,?,?,?,?,?,?,?)',
                    (title, 'Wikipedia ' + lang + ': ' + cat, 'India', 'IN',
                     framework, model, 'country-broad-scraper:wikipedia-' + lang, 'formal')
                )
                conn.commit()
                existing.add(title.lower())
                inserted += 1
                new_count += 1
            else:
                print('  [DRY-RUN]', title[:55], '(' + lang + ')')
                new_count += 1
        print(lang + '.wikipedia Category:' + cat[:35], '->', len(members), 'found,', new_count, 'new')
        time.sleep(0.8)

    print('\nInserted:', inserted, '| Dedup skipped:', skipped)
    c.execute("SELECT COUNT(*) FROM organizations WHERE country_code='IN'")
    print('India total now:', c.fetchone()[0])
    conn.close()

if __name__ == '__main__':
    main()

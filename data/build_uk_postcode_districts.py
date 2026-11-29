"""
Build data/sources/uk_postcode_districts.json: one centroid for each postcode
district in Great Britain.

A postcode district is the first half of a postcode ("LS6" in "LS6 1AA"). It
covers a few thousand addresses, so its centroid says which part of which town
an organization is in without pointing at a building. match_charity_register.py
uses this table to place a registered charity from the district of its
published contact postcode, so that no full postcode is ever geocoded.

Input: Ordnance Survey Code-Point Open, the CSV download (codepo_gb.zip),
published under the Open Government Licence v3.0:

    https://api.os.uk/downloads/v1/products/CodePointOpen/downloads?area=GB&format=CSV&redirect

The download is not kept in git (data/sources/os-codepoint-open-cache/). The
table built from it is, with the attribution the licence asks for.

Method: a district's centroid is the mean easting and northing of its postcode
units that have coordinates (positional quality other than 90), converted from
the National Grid to WGS84 latitude and longitude and rounded to 4 decimals.
The conversion is the Ordnance Survey's published seven-parameter (Helmert)
transformation, good to about 5 metres, which is far finer than a district.

Code-Point Open covers England, Scotland and Wales. Northern Ireland (BT), the
Channel Islands and the Isle of Man are not in it, so they are not in the
table, and a row whose district is missing from the table is left off the map.

    python data/build_uk_postcode_districts.py --codepoint path/to/codepo_gb.zip
"""
import argparse
import csv
import io
import json
import math
import sys
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / 'data' / 'sources' / 'uk_postcode_districts.json'
SOURCE_URL = 'https://api.os.uk/downloads/v1/products/CodePointOpen/downloads?area=GB&format=CSV&redirect'
NO_COORDINATES = '90'  # positional quality indicator: no coordinates available

# Constants from Ordnance Survey, "A Guide to Coordinate Systems in Great
# Britain": the Airy 1830 ellipsoid, the National Grid projection, the GRS80 /
# WGS84 ellipsoid, and the OSGB36 -> WGS84 Helmert transformation.
AIRY_A, AIRY_B = 6377563.396, 6356256.909
WGS_A, WGS_B = 6378137.000, 6356752.3141
SCALE_F0 = 0.9996012717
ORIGIN_LAT, ORIGIN_LON = math.radians(49), math.radians(-2)
ORIGIN_E, ORIGIN_N = 400000.0, -100000.0
HELMERT_SHIFT_M = (446.448, -125.157, 542.060)
HELMERT_SCALE_PPM = -20.4894
HELMERT_ROTATION_ARCSEC = (0.1502, 0.2470, 0.8421)


def grid_to_airy(easting, northing):
    """National Grid easting/northing -> latitude/longitude on Airy 1830, in radians."""
    a, b = AIRY_A, AIRY_B
    e2 = 1 - (b * b) / (a * a)
    n = (a - b) / (a + b)
    lat, m = ORIGIN_LAT, 0.0
    while True:
        lat += (northing - ORIGIN_N - m) / (a * SCALE_F0)
        d, s = lat - ORIGIN_LAT, lat + ORIGIN_LAT
        m = b * SCALE_F0 * (
            (1 + n + 1.25 * n ** 2 + 1.25 * n ** 3) * d
            - (3 * n + 3 * n ** 2 + 21 / 8 * n ** 3) * math.sin(d) * math.cos(s)
            + (15 / 8 * n ** 2 + 15 / 8 * n ** 3) * math.sin(2 * d) * math.cos(2 * s)
            - 35 / 24 * n ** 3 * math.sin(3 * d) * math.cos(3 * s))
        if abs(northing - ORIGIN_N - m) < 1e-5:
            break
    sin, cos, tan = math.sin(lat), math.cos(lat), math.tan(lat)
    nu = a * SCALE_F0 / math.sqrt(1 - e2 * sin ** 2)
    rho = a * SCALE_F0 * (1 - e2) / (1 - e2 * sin ** 2) ** 1.5
    eta2 = nu / rho - 1
    de = easting - ORIGIN_E
    lat = (lat
           - tan / (2 * rho * nu) * de ** 2
           + tan / (24 * rho * nu ** 3) * (5 + 3 * tan ** 2 + eta2 - 9 * tan ** 2 * eta2) * de ** 4
           - tan / (720 * rho * nu ** 5) * (61 + 90 * tan ** 2 + 45 * tan ** 4) * de ** 6)
    lon = (ORIGIN_LON
           + de / (cos * nu)
           - de ** 3 / (cos * 6 * nu ** 3) * (nu / rho + 2 * tan ** 2)
           + de ** 5 / (cos * 120 * nu ** 5) * (5 + 28 * tan ** 2 + 24 * tan ** 4)
           - de ** 7 / (cos * 5040 * nu ** 7) * (61 + 662 * tan ** 2 + 1320 * tan ** 4 + 720 * tan ** 6))
    return lat, lon


def airy_to_wgs84(lat, lon):
    """Latitude/longitude on Airy 1830 (radians) -> WGS84 degrees, by the Helmert transformation."""
    e2 = 1 - (AIRY_B * AIRY_B) / (AIRY_A * AIRY_A)
    nu = AIRY_A / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    x = nu * math.cos(lat) * math.cos(lon)
    y = nu * math.cos(lat) * math.sin(lon)
    z = (1 - e2) * nu * math.sin(lat)

    tx, ty, tz = HELMERT_SHIFT_M
    scale = 1 + HELMERT_SCALE_PPM * 1e-6
    rx, ry, rz = (math.radians(arcsec / 3600) for arcsec in HELMERT_ROTATION_ARCSEC)
    x, y, z = (tx + scale * x - rz * y + ry * z,
               ty + rz * x + scale * y - rx * z,
               tz - ry * x + rx * y + scale * z)

    e2 = 1 - (WGS_B * WGS_B) / (WGS_A * WGS_A)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(20):
        nu = WGS_A / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        previous, lat = lat, math.atan2(z + e2 * nu * math.sin(lat), p)
        if abs(lat - previous) < 1e-12:
            break
    return math.degrees(lat), math.degrees(math.atan2(y, x))


def grid_to_wgs84(easting, northing):
    return airy_to_wgs84(*grid_to_airy(easting, northing))


def district_of(postcode):
    """Code-Point Open writes a postcode with the unit in its last three characters."""
    return postcode.replace(' ', '')[:-3].upper()


def district_centroids(rows):
    """rows of (postcode, positional quality, easting, northing) -> {district: (lat, lon, units)}."""
    sums = defaultdict(lambda: [0.0, 0.0, 0])
    for postcode, quality, easting, northing in rows:
        easting, northing = float(easting), float(northing)
        if str(quality).strip() == NO_COORDINATES or not easting or not northing:
            continue
        bucket = sums[district_of(postcode)]
        bucket[0] += easting
        bucket[1] += northing
        bucket[2] += 1
    out = {}
    for district, (east, north, units) in sorted(sums.items()):
        lat, lon = grid_to_wgs84(east / units, north / units)
        out[district] = (round(lat, 4), round(lon, 4), units)
    return out


def read_codepoint(zip_path):
    """Yield (postcode, quality, easting, northing) from every CSV in the download."""
    with zipfile.ZipFile(zip_path) as archive:
        for name in sorted(archive.namelist()):
            if not name.lower().startswith('data/csv/') or not name.lower().endswith('.csv'):
                continue
            with archive.open(name) as handle:
                for row in csv.reader(io.TextIOWrapper(handle, encoding='utf-8', newline='')):
                    if len(row) >= 4:
                        yield row[0], row[1], row[2], row[3]


def read_doc(zip_path, name):
    with zipfile.ZipFile(zip_path) as archive:
        try:
            return archive.read(name).decode('cp1252')
        except KeyError:
            return ''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--codepoint', required=True, help='path to the Code-Point Open CSV download (codepo_gb.zip)')
    ap.add_argument('--out', default=str(OUT_PATH), help=f'where to write the table (default: {OUT_PATH})')
    args = ap.parse_args()
    zip_path = Path(args.codepoint)
    if not zip_path.is_file():
        sys.exit(f'Code-Point Open download missing: {zip_path}. Nothing was written.')

    centroids = district_centroids(read_codepoint(zip_path))
    metadata = dict(line.split(':', 1) for line in read_doc(zip_path, 'Doc/metadata.txt').splitlines()
                    if ':' in line and not line.startswith(' '))
    attribution = [line.strip() for line in read_doc(zip_path, 'Doc/licence.txt').splitlines()
                   if line.strip().startswith('Contains ')]
    header = {
        'source': 'Ordnance Survey Code-Point Open',
        'source_url': SOURCE_URL,
        'source_copyright_date': metadata.get('COPYRIGHT DATE', '').strip(),
        'source_royal_mail_update_date': metadata.get('RM UPDATE DATE', '').strip(),
        'licence': 'Open Government Licence v3.0',
        'attribution': attribution,
        'method': 'Mean easting and northing of the postcode units in each district that have coordinates, '
                  'converted from the National Grid (OSGB36) to WGS84 with the Ordnance Survey Helmert '
                  'transformation and rounded to 4 decimals. Great Britain only.',
        'columns': ['lat', 'lon', 'postcode_units'],
        'built': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
        'built_by': 'data/build_uk_postcode_districts.py',
        'district_count': len(centroids),
    }
    # One district per line, so a later rebuild shows up as a readable diff.
    lines = [json.dumps(header, indent=1, ensure_ascii=False)[:-2] + ',', ' "districts": {']
    items = list(centroids.items())
    for i, (district, (lat, lon, units)) in enumerate(items):
        lines.append(f'  {json.dumps(district)}: [{lat}, {lon}, {units}]' + (',' if i < len(items) - 1 else ''))
    lines += [' }', '}']
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    json.loads(out.read_text(encoding='utf-8'))  # the hand-laid-out file must still be JSON

    units = sum(v[2] for v in centroids.values())
    print(f'{len(centroids):,} postcode districts from {units:,} postcode units -> {out}')


if __name__ == '__main__':
    main()

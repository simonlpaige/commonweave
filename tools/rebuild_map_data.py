"""
rebuild_map_data.py - DEPRECATED SHIM (2026-07-03 red-team).

This used to be a second, drifted copy of the map exporter. The single
canonical exporter is now data/build_map_v2.py (schema-adaptive, OPSEC
masking, section canonicalization). This wrapper exists so the scheduled
sync-frontend-stats.js job and any muscle memory keep working.

Run against a SNAPSHOT copy, never the live DB (data/DB-SAFETY.md):
  COMMONWEAVE_DB=/path/to/snapshot.db python3 tools/rebuild_map_data.py
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.join(HERE, '..', 'data', 'build_map_v2.py')

spec = importlib.util.spec_from_file_location('build_map_v2', V2)
m = importlib.util.module_from_spec(spec)
sys.argv = ['build_map_v2.py']
spec.loader.exec_module(m)

db_override = os.environ.get('COMMONWEAVE_DB')
if db_override:
    m.DB_PATH = db_override

if __name__ == '__main__':
    m.main()

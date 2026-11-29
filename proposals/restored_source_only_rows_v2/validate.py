#!/usr/bin/env python3
import json
from pathlib import Path
p=Path(__file__).resolve().parent
m=json.loads((p/'manifest.json').read_text());r=json.loads((p/'review_required.json').read_text());o=json.loads((p/'corrections.json').read_text());b=json.loads((p/'weather_mcp_batches.json').read_text())
assert m['source_timestamps']==83 and m['source_archive_rows']==165 and len(r)==83 and not o
assert m['RESTORED']==0 and m['ESTIMATED']==0 and m['REVIEW_REQUIRED']==83 and b['batch_count']==0
print('PASS: source-only package is review-only with zero operations')

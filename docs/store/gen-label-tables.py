#!/usr/bin/env python3
"""Print the field-by-field tables used in data-safety.md and apple-privacy-label.md,
derived only from schema/disclosure.json. Usage: python3 -I gen-label-tables.py <repo root> play|apple"""
import json, sys, pathlib, collections
root = pathlib.Path(sys.argv[1]); which = sys.argv[2]
d = json.load(open(root / 'schema/disclosure.json', encoding='utf-8'))
key = 'play_data_type' if which == 'play' else 'apple_data_type'
groups = collections.OrderedDict()
for f in d['fields']:
    groups.setdefault(f[key], []).append(f)
print('| Store type | Field | Schemas | Platforms | Consent line | Destination | Public |')
print('|---|---|---|---|---|---|---|')
for t, fs in sorted(groups.items(), key=lambda x: (x[0] == 'none', x[0])):
    for f in fs:
        pub = f['public'] + ('' if f['destination'] in ('public', 'aggregate_only', 'server', 'server_hashed', 'transport_only') else '')
        print(f"| {t if t != 'none' else 'none (not declared)'} | `{f['field']}` | {','.join(f['schemas'])} | {','.join(f['platforms'])} | {f['consent_line']} | {f['destination']} | {pub} |")

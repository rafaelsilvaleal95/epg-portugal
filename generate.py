#!/usr/bin/env python3
"""Merge XMLTV programme metadata; no streaming URLs or credentials."""
import argparse
import copy
import gzip
import html
import io
import json
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
MAX_BYTES = 100 * 1024 * 1024

def fetch(url):
    if not url.startswith('https://'):
        raise ValueError('A fonte deve usar HTTPS')
    request = urllib.request.Request(url, headers={'User-Agent': 'EPG-Portugal/1.0', 'Accept-Encoding': 'identity'})
    with urllib.request.urlopen(request, timeout=40) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Ficheiro demasiado grande')
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('XML descomprimido demasiado grande')
    return raw

def parse_time(value):
    match = re.fullmatch(r'(\d{14})(?:\s*([+-]\d{4}|Z))?', value or '')
    if not match:
        raise ValueError('Horário inválido')
    dt = datetime.strptime(match[1], '%Y%m%d%H%M%S')
    zone = match[2]
    if not zone or zone == 'Z':
        return dt.replace(tzinfo=UTC)
    return datetime.strptime(match[1] + zone, '%Y%m%d%H%M%S%z').astimezone(UTC)

def fmt_time(value):
    return value.astimezone(UTC).strftime('%Y%m%d%H%M%S +0000')

def clean_name(value):
    value = unicodedata.normalize('NFKD', value.casefold())
    value = ''.join(c for c in value if not unicodedata.combining(c))
    value = re.sub(r'[^a-z0-9+]+', ' ', value).strip()
    value = re.sub(r'^(?:pt|portugal)\s+', '', value)
    # Strip only quality suffixes, never country/region or timeshift labels.
    value = re.sub(r'\s+(?:hd|fhd|uhd|sd|4k|720p|1080p|2160p)$', '', value)
    return value.strip()

def canonical(name, source, source_id, config):
    special = config.get('id_overrides', {}).get(f'{source}:{source_id}')
    if special:
        return special
    cleaned = clean_name(name)
    cleaned = config.get('aliases', {}).get(cleaned, cleaned)
    result = cleaned.replace('+', 'plus').replace(' ', '')
    return result + '.pt' if result else None

def read_guide(raw, source, config, now, previous=False):
    # Reject DTD/entity declarations other than the normal external XMLTV DTD.
    if b'<!ENTITY' in raw.upper() or re.search(br'<!DOCTYPE[^>]*\[', raw, re.I):
        raise ValueError('XML com entidades ou DTD interno não permitido')
    root = ET.fromstring(raw)
    if root.tag != 'tv':
        raise ValueError('A resposta não é XMLTV')
    channel_groups = defaultdict(list)
    for node in root.findall('channel'):
        sid = node.get('id')
        name = node.findtext('display-name') or sid
        if not sid or not name:
            continue
        key = sid if previous else canonical(name, source, sid, config)
        if key:
            channel_groups[key].append((sid, node, name))
    # For duplicate name variants in one source, choose ONE complete schedule.
    limit_start = now - timedelta(hours=config['history_hours'])
    limit_end = now + timedelta(days=config['future_days'])
    programmes = defaultdict(list)
    for p in root.findall('programme'):
        try:
            start, end = parse_time(p.get('start')), parse_time(p.get('stop'))
        except (ValueError, TypeError):
            continue
        if end <= start or end <= limit_start or start >= limit_end or not p.findtext('title'):
            continue
        programmes[p.get('channel')].append((start, end, p))
    result = {}
    for key, variants in channel_groups.items():
        options = []
        for sid, node, name in variants:
            unique = {}
            for start, end, p in programmes[sid]:
                unique.setdefault((start, end), (start, end, p))
            # Keep one non-overlapping schedule per channel. Discard conflicting entries.
            entries = []
            for item in sorted(unique.values(), key=lambda p: (p[0], p[1])):
                if entries and item[0] < entries[-1][1]:
                    continue
                entries.append(item)
            if not any(end > now for start, end, p in entries):
                continue
            horizon = now + timedelta(hours=24)
            coverage = sum(max(0, (min(end, horizon)-max(start, now)).total_seconds()) for start,end,p in entries)
            if coverage <= 0:
                continue
            options.append({'node': node, 'name': name, 'entries': entries, 'coverage': coverage, 'source': source, 'previous': previous})
        if options:
            result[key] = max(options, key=lambda x: (x['coverage'], len(x['entries'])))
    return result

def choose(guides):
    merged = {}
    for guide in guides:
        for key, candidate in guide.items():
            current = merged.get(key)
            # Prefer greater coverage, and fresh sources on ties; list order breaks remaining ties.
            if current is None or (candidate['coverage'], not candidate['previous']) > (current['coverage'], not current['previous']):
                merged[key] = candidate
    return merged

def write_outputs(out, merged, statuses, now):
    out.mkdir(parents=True, exist_ok=True)
    tv = ET.Element('tv', {'generator-info-name': 'EPG Portugal'})
    details=[]
    for key, item in sorted(merged.items()):
        ch = copy.deepcopy(item['node']); ch.set('id', key); tv.append(ch)
        future = max(end for start,end,p in item['entries'])
        details.append({'id': key, 'name': item['name'], 'source': item['source'], 'programmes': len(item['entries']), 'until': future.isoformat()})
    for key, item in sorted(merged.items()):
        for start,end,original in item['entries']:
            p = copy.deepcopy(original); p.set('channel', key); p.set('start',fmt_time(start)); p.set('stop',fmt_time(end)); tv.append(p)
    xml = ET.tostring(tv, encoding='utf-8', xml_declaration=True)
    (out/'epg.xml').write_bytes(xml)
    (out/'epg.xml.gz').write_bytes(gzip.compress(xml, mtime=0))
    (out/'channels.txt').write_text(''.join(f"{d['id']}\t{d['name']}\n" for d in details), encoding='utf-8')
    report={'generated_at':now.isoformat(),'channels':len(details),'programmes':sum(d['programmes'] for d in details),'sources':statuses,'details':details}
    (out/'status.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    esc=html.escape
    cards=''.join(f'<div class="source"><b>{esc(s["name"])}</b><span class="{("ok" if s["ok"] else "bad")}">{("Disponível" if s["ok"] else "Falhou")}</span><small>{esc(s["detail"])}</small></div>' for s in statuses)
    rows=''.join(f'<tr><td>{esc(d["name"])}</td><td><code>{esc(d["id"])}</code></td><td>{esc(d["source"])}</td><td>{d["programmes"]}</td></tr>' for d in details)
    template='''<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>EPG Portugal</title><style>
*{box-sizing:border-box}body{margin:0;background:#10151d;color:#eef2f8;font-family:Helvetica,Arial,sans-serif;font-size:15px}main{max-width:1080px;padding:48px 24px;margin:auto}h1{font-size:clamp(34px,6vw,60px);letter-spacing:-.05em;margin:8px 0 12px}p,small{color:#a9b5c5;line-height:1.55}.tag{color:#84d7c3;font-weight:bold;letter-spacing:.08em}a{color:inherit}nav{display:flex;flex-wrap:wrap;gap:12px;margin:26px 0}.btn{background:#84d7c3;color:#132b28;border-radius:10px;padding:13px 18px;font-weight:bold;text-decoration:none}.secondary{background:#273442;color:#e5edf6}.stats,.sources{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:22px 0}.stat,.source{background:#19232f;border:1px solid #293849;border-radius:16px;padding:19px;display:grid;gap:8px}.stat strong{font-size:28px}.ok{color:#84d7c3}.bad{color:#ffb1a4}.table{overflow:auto;background:#19232f;border-radius:14px;border:1px solid #293849}table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:12px 15px;border-bottom:1px solid #293849}th{color:#a9b5c5;font-weight:600}code{color:#c3e7df}input{width:100%;border:1px solid #394858;border-radius:10px;padding:14px;background:#131d27;color:white;font:inherit;margin:0 0 12px}.foot{margin-top:24px;font-size:13px}</style></head><body><main><span class="tag">GUIA TV · PORTUGAL</span><h1>EPG Portugal</h1><p>Guia de programação XMLTV para o TiviMate. Apenas metadados de programação.</p><nav><a class="btn" href="epg.xml.gz">EPG XMLTV (.gz)</a><a class="btn secondary" href="epg.xml">XML sem compressão</a><a class="btn secondary" href="channels.txt">Identificadores</a></nav><div class="stats"><div class="stat"><small>Canais com programação válida</small><strong>CHANNELS</strong></div><div class="stat"><small>Programas</small><strong>PROGRAMMES</strong></div><div class="stat"><small>Última geração (UTC)</small><b>DATE</b></div></div><h2>Estado das fontes</h2><div class="sources">CARDS</div><h2>Canais</h2><input id="filter" placeholder="Pesquisar canal ou identificador" aria-label="Pesquisar canais"><div class="table"><table><thead><tr><th>Canal</th><th>tvg-id</th><th>Fonte</th><th>Programas</th></tr></thead><tbody>ROWS</tbody></table></div><p class="foot">Os dados pertencem às respetivas fontes. O estado reflete a última geração bem-sucedida; verifica também a data e o estado das Actions. A programação pode sofrer alterações.</p></main><script>document.getElementById('filter').addEventListener('input',e=>{const v=e.target.value.toLowerCase();for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(v)})</script></body></html>'''
    for key,value in [('CHANNELS',str(report['channels'])),('PROGRAMMES',str(report['programmes'])),('DATE',now.strftime('%d/%m/%Y · %H:%M')),('CARDS',cards),('ROWS',rows)]:
        template=template.replace(key,value)
    (out/'index.html').write_text(template,encoding='utf-8')
    return report

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--config',default='sources.json');parser.add_argument('--output',default='public');parser.add_argument('--previous-url',default=''); args=parser.parse_args()
    config=json.loads(Path(args.config).read_text(encoding='utf-8')); now=datetime.now(UTC)
    guides=[]; statuses=[]
    for source in config['sources']:
        if not source.get('enabled',True): continue
        name=source['name']
        try:
            guide=read_guide(fetch(source['url']),name,config,now)
            if not guide: raise ValueError('Sem programação nas próximas 24 horas')
            guides.append(guide); statuses.append({'name':name,'ok':True,'detail':f'{len(guide)} canais válidos'})
        except Exception as e:
            statuses.append({'name':name,'ok':False,'detail':str(e)[:200]}); print(f'AVISO {name}: {e}',file=sys.stderr)
    if not guides:
        raise SystemExit('Nenhuma fonte válida. Publicação cancelada; mantém-se a versão anterior.')
    if args.previous_url:
        try:
            prev=read_guide(fetch(args.previous_url),'Backup anterior',config,now,previous=True)
            if prev: guides.append(prev)
        except Exception as e: print(f'Backup indisponível: {e}',file=sys.stderr)
    merged=choose(guides)
    if len(merged)<config['minimum_channels']:
        raise SystemExit(f'Só {len(merged)} canais válidos; publicação cancelada.')
    report=write_outputs(Path(args.output),merged,statuses,now)
    print(f"EPG gerado: {report['channels']} canais, {report['programmes']} programas")

if __name__=='__main__': main()

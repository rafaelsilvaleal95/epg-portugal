"""Publish aggregate health information only, without any programme data."""
import html
import json
from pathlib import Path
from datetime import datetime

report = json.loads(Path('/tmp/epg-validation/status.json').read_text(encoding='utf-8'))
out = Path('public')
out.mkdir(exist_ok=True)
cards = ''.join(
    '<article><strong>' + html.escape(s['name']) + '</strong><span class="' +
    ('ok' if s['ok'] else 'warn') + '">' +
    ('Disponível' if s['ok'] else 'Sem dados válidos') + '</span></article>'
    for s in report['sources']
)
date = datetime.fromisoformat(report['generated_at']).strftime('%d/%m/%Y · %H:%M UTC')
page = """<!doctype html>
<html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>EPG Portugal · Estado</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#eaf1f7;background:#111822;font:15px Helvetica,Arial,sans-serif}
main{max-width:980px;margin:auto;padding:clamp(24px,6vw,64px) 24px}
header{margin-bottom:28px}.eyebrow{font-size:13px;font-weight:bold;color:#8ce4c7}
h1{font-size:clamp(38px,7vw,72px);letter-spacing:-.05em;line-height:1;margin:14px 0}
p,small{color:#a7b6c4;line-height:1.55}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:24px 0}
.metric,article{background:#1b2634;border:1px solid #334455;border-radius:16px;padding:20px}
.metric{display:flex;flex-direction:column;gap:12px}.metric b{font-size:32px;letter-spacing:-.03em}
.sources{display:grid;gap:8px}article{display:flex;gap:12px;flex-wrap:wrap;justify-content:space-between}
.ok{color:#8ce4c7}.warn{color:#ffcb83}.notice{padding:18px;border:1px solid #405463;border-radius:14px;background:#1a2934;margin:26px 0}
a{color:#8ce4c7}h2{font-size:19px;margin-top:30px}
</style></head>
<body><main><header><span class="eyebrow">GUIA ELETRÓNICO DE PROGRAMAÇÃO</span>
<h1>EPG Portugal</h1><p>Estado das fontes e validação automática.</p></header>
<div class="stats"><div class="metric"><small>Canais encontrados</small><b>CHANNELS</b></div>
<div class="metric"><small>Programas validados</small><b>PROGRAMMES</b></div>
<div class="metric"><small>Último teste</small><strong>DATE</strong></div></div>
<div class="notice"><strong>EPG ainda não publicado</strong><p>A instalação está operacional. Esta página publica apenas estatísticas agregadas; a disponibilização do XMLTV aguarda confirmação de autorização das fontes.</p></div>
<h2>Fontes</h2><section class="sources">CARDS</section>
<p>Consulta os <a href="https://github.com/rafaelsilvaleal95/epg-portugal/actions">testes e atualizações no GitHub</a>.</p>
</main></body></html>"""
page = page.replace('CHANNELS', str(report['channels'])).replace('PROGRAMMES', str(report['programmes'])).replace('DATE', date).replace('CARDS', cards)
(out/'index.html').write_text(page, encoding='utf-8')
print('Página de estado gerada. Nenhum dado XMLTV publicado.')

import gzip
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from generate import read_guide, choose, write_outputs, canonical, fmt_time

NOW=datetime(2027,1,1,12,tzinfo=timezone.utc)
CONFIG={'history_hours':24,'future_days':7,'aliases':{},'id_overrides':{}}

def fixture(cid, name, hours, start_offset=-1):
    root=ET.Element('tv'); c=ET.SubElement(root,'channel',id=cid);ET.SubElement(c,'display-name').text=name
    for n in range(start_offset,hours):
        p=ET.SubElement(root,'programme',channel=cid,start=fmt_time(NOW+timedelta(hours=n)),stop=fmt_time(NOW+timedelta(hours=n+1)))
        ET.SubElement(p,'title').text='Programa de teste'
    return ET.tostring(root)

class TestEPG(unittest.TestCase):
    def test_quality_ids(self):
        self.assertEqual(canonical('RTP 1 HD','one','x',CONFIG),'rtp1.pt')
        self.assertNotEqual(canonical('RTP 1 +1','one','x',CONFIG),'rtp1.pt')
        self.assertNotEqual(canonical('SIC Internacional','one','x',CONFIG),'sic.pt')
    def test_merge_and_fallback(self):
        a=read_guide(fixture('different','RTP 1 HD',2),'first',CONFIG,NOW)
        b=read_guide(fixture('another','RTP1',24),'second',CONFIG,NOW)
        c=read_guide(fixture('tv2','RTP 2',24),'second',CONFIG,NOW)
        merged=choose([a,b,c]); self.assertEqual(set(merged),{'rtp1.pt','rtp2.pt'});self.assertEqual(merged['rtp1.pt']['source'],'second')
        self.assertEqual(choose([{},b])['rtp1.pt']['source'],'second')
    def test_reject_stale_and_non_xmltv(self):
        self.assertEqual(read_guide(fixture('x','RTP1',-1,-3),'first',CONFIG,NOW),{})
        with self.assertRaises(ValueError):read_guide(b'<html/>','first',CONFIG,NOW)
    def test_write_and_read_backup(self):
        guide=read_guide(fixture('other','RTP 1 HD',4),'first',CONFIG,NOW)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td); write_outputs(out,guide,[{'name':'first','ok':True,'detail':'Teste'}],NOW)
            raw=gzip.decompress((out/'epg.xml.gz').read_bytes()); self.assertEqual(raw,(out/'epg.xml').read_bytes())
            root=ET.fromstring(raw); self.assertEqual(root.find('channel').get('id'),'rtp1.pt'); self.assertEqual(root.find('programme').get('channel'),'rtp1.pt')
            self.assertEqual(json.loads((out/'status.json').read_text())['channels'],1)
            self.assertIn('rtp1.pt',read_guide(raw,'backup',CONFIG,NOW,previous=True))

if __name__=='__main__':unittest.main()

import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as truthlens_app


SAMPLE_HISTORY = [
    {
        'id': '20261229120000000001',
        'timestamp': '2026-12-29T12:00:00+05:30',
        'title': '=CMD("calc") Dangerous Headline',
        'mode': 'Pasted text',
        'source_url': '',
        'status': 'SUPPORTED',
        'reason': 'Multiple matching sources found.',
        'word_count': 42,
        'checked': True,
        'evidence': [
            {
                'title': 'Global Summit Opens - Reuters',
                'summary': 'Leaders met today for the annual climate summit.',
                'url': 'https://www.reuters.com/world/summit',
                'publisher': 'Reuters',
                'published': 'Tue, 29 Dec 2026 10:00:00 GMT',
                'overlap': 0.45,
                'trusted_hint': True,
            }
        ],
    },
    {
        'id': '20261229110000000002',
        'timestamp': '2026-12-29T11:00:00+05:30',
        'title': '-Breaking local update',
        'mode': 'Article URL',
        'source_url': 'https://example.com/news',
        'status': 'UNVERIFIED',
        'reason': 'No sufficiently relevant evidence was found.',
        'word_count': 25,
        'checked': True,
        'evidence': [],
    },
]


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.history_path = Path(self.tmpdir.name) / 'history.json'
        self.history_path.write_text(json.dumps(SAMPLE_HISTORY), encoding='utf-8')
        self.orig_history = truthlens_app.HISTORY
        truthlens_app.HISTORY = self.history_path
        truthlens_app.app.config['TESTING'] = True
        self.client = truthlens_app.app.test_client()

    def tearDown(self):
        truthlens_app.HISTORY = self.orig_history
        self.tmpdir.cleanup()

    def test_csv_export_alignment_and_formula_safety(self):
        res = self.client.get('/history/export.csv')
        self.assertEqual(res.status_code, 200)
        cd = res.headers.get('Content-Disposition', '')
        self.assertIn('truthlens_history_', cd)
        self.assertTrue(cd.endswith('.csv"') or '.csv' in cd)

        text = res.data.decode('utf-8-sig')
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(
            rows[0],
            ['Timestamp', 'Headline', 'Input type', 'Source URL', 'Evidence status', 'Explanation', 'Word count'],
        )
        self.assertEqual(len(rows), 3)
        self.assertTrue(rows[1][1].startswith("'=CMD"))
        self.assertTrue(rows[2][1].startswith("'-Breaking"))
        self.assertEqual(rows[1][6], '42')

    def test_xlsx_export_structure_and_safety(self):
        res = self.client.get('/history/export.xlsx')
        self.assertEqual(res.status_code, 200)
        wb = load_workbook(io.BytesIO(res.data))
        ws = wb.active
        self.assertEqual(ws.freeze_panes, 'A2')
        headers = [c.value for c in ws[1]]
        self.assertEqual(
            headers,
            ['Timestamp', 'Headline', 'Input type', 'Source URL', 'Evidence status', 'Explanation', 'Word count'],
        )
        self.assertEqual(ws.max_row, 3)
        self.assertTrue(str(ws['B2'].value).startswith("'=CMD"))
        self.assertEqual(ws['G2'].value, 42)

    def test_json_md_txt_history_exports(self):
        res_json = self.client.get('/history/export.json')
        self.assertEqual(res_json.status_code, 200)
        data = json.loads(res_json.data.decode('utf-8'))
        self.assertEqual(data['count'], 2)
        self.assertEqual(data['status_filter'], 'ALL')
        self.assertIn('disclaimer', data)

        res_md = self.client.get('/history/export.md')
        self.assertEqual(res_md.status_code, 200)
        md = res_md.data.decode('utf-8')
        self.assertIn('# TruthLens AI — Analysis History', md)
        self.assertIn('SUPPORTED', md)

        res_txt = self.client.get('/history/export.txt')
        self.assertEqual(res_txt.status_code, 200)
        txt = res_txt.data.decode('utf-8')
        self.assertIn('TRUTHLENS AI — ANALYSIS HISTORY', txt)
        self.assertIn('https://example.com/news', txt)

    def test_status_filter_and_query_route(self):
        res = self.client.get('/history/export?format=json&status=SUPPORTED')
        self.assertEqual(res.status_code, 200)
        self.assertIn('truthlens_history_supported_', res.headers.get('Content-Disposition', ''))
        data = json.loads(res.data.decode('utf-8'))
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['status_filter'], 'SUPPORTED')
        self.assertEqual(data['records'][0]['id'], '20261229120000000001')

        bad_status = self.client.get('/history/export.csv?status=INVALID')
        self.assertEqual(bad_status.status_code, 400)

        bad_fmt = self.client.get('/history/export.xml')
        self.assertEqual(bad_fmt.status_code, 404)

    def test_history_page_filter_rendering(self):
        res = self.client.get('/history?status=UNVERIFIED')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')
        self.assertIn('-Breaking local update', html)
        self.assertNotIn('Dangerous Headline', html)
        self.assertIn('Print / PDF', html)

    def test_single_analysis_export_endpoints(self):
        res_json = self.client.get('/analysis/20261229120000000001/export.json')
        self.assertEqual(res_json.status_code, 200)
        payload = json.loads(res_json.data.decode('utf-8'))
        self.assertEqual(len(payload['evidence']), 1)
        self.assertEqual(payload['evidence'][0]['publisher'], 'Reuters')

        res_md = self.client.get('/analysis/20261229120000000001/export.md')
        self.assertEqual(res_md.status_code, 200)
        md = res_md.data.decode('utf-8')
        self.assertIn('https://www.reuters.com/world/summit', md)
        self.assertIn('45% term overlap', md)

        res_txt = self.client.get('/analysis/20261229120000000001/export.txt')
        self.assertEqual(res_txt.status_code, 200)
        txt = res_txt.data.decode('utf-8')
        self.assertIn('Reuters', txt)
        self.assertIn('https://www.reuters.com/world/summit', txt)

        self.assertEqual(self.client.get('/analysis/missing/export.json').status_code, 404)
        self.assertEqual(self.client.get('/analysis/20261229120000000001/export.csv').status_code, 404)

    def test_analyze_flow_renders_single_export_links(self):
        mock_evidence = [
            {
                'title': 'Climate Accord Signed - BBC',
                'summary': 'Nations agreed on emissions targets.',
                'url': 'https://www.bbc.com/news/climate',
                'publisher': 'BBC',
                'published': 'Tue, 29 Dec 2026 12:00:00 GMT',
                'overlap': 0.5,
                'trusted_hint': True,
            },
            {
                'title': 'Summit Reaches Deal - Reuters',
                'summary': 'Nations agreed on emissions targets today.',
                'url': 'https://www.reuters.com/climate',
                'publisher': 'Reuters',
                'published': 'Tue, 29 Dec 2026 12:05:00 GMT',
                'overlap': 0.48,
                'trusted_hint': True,
            },
        ]
        with patch.object(truthlens_app, 'search_evidence', return_value=mock_evidence):
            res = self.client.post(
                '/analyze',
                data={
                    'title': 'Climate Accord Signed Today',
                    'article': 'Nations agreed on new emissions targets during the annual climate summit in Geneva.',
                },
            )
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')
        self.assertIn('/export.json', html)
        self.assertIn('/export.md', html)
        self.assertIn('/export.txt', html)
        self.assertIn('Print / PDF', html)

        saved = json.loads(self.history_path.read_text(encoding='utf-8'))
        newest_id = saved[0]['id']
        dl = self.client.get(f'/analysis/{newest_id}/export.json')
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(len(json.loads(dl.data.decode('utf-8'))['evidence']), 2)


if __name__ == '__main__':
    unittest.main()

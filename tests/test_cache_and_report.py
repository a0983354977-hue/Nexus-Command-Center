import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.meta'))

from cache import load_cache_state, save_cache_state
from scanner import scan_environment_detailed
from registry import build_health_report, _run_schema_sync
from governance import emit_error_context, GovernanceMode


class CacheAndReportTests(unittest.TestCase):
    def test_scan_writes_cache_state(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            (tmp_path / 'app.py').write_text('print("hi")\n', encoding='utf-8')

            result = scan_environment_detailed(str(tmp_path), max_depth=3)
            cache_path = tmp_path / 'cache' / 'state.json'

            self.assertTrue(cache_path.exists())
            state = load_cache_state(cache_path)
            self.assertIn('modules', state)
            self.assertIn('python', state['modules'])
            self.assertEqual(result['modules']['python'][0]['language'], 'python')

    def test_report_surfaces_alerts(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            (tmp_path / 'cache').mkdir(exist_ok=True)
            (tmp_path / 'logs').mkdir(exist_ok=True)
            (tmp_path / 'schema').mkdir(exist_ok=True)
            (tmp_path / 'schema' / 'example.fbs').write_text('table Example { id:int; }\n', encoding='utf-8')
            (tmp_path / 'logs' / 'governance.log').write_text('HIGH: schema drift detected\n', encoding='utf-8')

            state = {
                'modules': {'python': [{'language': 'python'}]},
                'active_environment': {'python': {'installed': False, 'command': 'python --version'}},
                'issues': [{'language': 'python', 'issue_type': 'environment_check_failed'}],
                'scanned_at': '2026-01-01T00:00:00',
            }
            save_cache_state(tmp_path / 'cache' / 'state.json', state)

            report = build_health_report(str(tmp_path))

            self.assertIn('Development Health Report', report)
            self.assertIn('Alerts', report)

    def test_schema_sync_writes_generated_outputs(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            (tmp_path / 'schema').mkdir(exist_ok=True)
            (tmp_path / 'schema' / 'example.fbs').write_text('table Example { id:int; }\n', encoding='utf-8')
            (tmp_path / 'cache').mkdir(exist_ok=True)

            result = _run_schema_sync(str(tmp_path))
            self.assertEqual(result['status'], 'synchronized')
            self.assertTrue((tmp_path / 'bindings' / 'python' / 'example_generated.py').exists())
            self.assertTrue((tmp_path / 'bindings' / 'zig' / 'example_generated.zig').exists())

    def test_error_context_hook_packs_payload(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            payload = emit_error_context(
                'schema_conflict',
                'Unable to repair schema contract mismatch',
                {'schema': 'example.fbs', 'workdir': str(tmp_path)},
                workdir=str(tmp_path),
            )
            self.assertTrue(payload['saved'])
            self.assertTrue((tmp_path / 'error_context.json').exists())
            data = json.loads((tmp_path / 'error_context.json').read_text(encoding='utf-8'))
            self.assertEqual(data['error_type'], 'schema_conflict')


if __name__ == '__main__':
    unittest.main()

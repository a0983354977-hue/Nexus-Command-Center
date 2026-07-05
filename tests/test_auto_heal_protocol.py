import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.meta'))

from governance import auto_heal


class AutoHealProtocolTest(unittest.TestCase):
    def test_auto_heal_returns_structured_result_for_missing_language(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = auto_heal('zig', tmpdir, env_check_cmd='zig version')
            self.assertIn('status', result)
            self.assertIn('message', result)
            self.assertIn('language', result)
            self.assertEqual(result['language'], 'zig')


if __name__ == '__main__':
    unittest.main()

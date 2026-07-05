import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.meta'))

from scanner import scan_environment


def test_scan_uses_language_definition_files(tmp_path):
    languages_dir = tmp_path / '.meta' / 'languages'
    languages_dir.mkdir(parents=True)
    (languages_dir / 'zig.yaml').write_text(
        """name: zig\ndisplay_name: Zig\nextensions:\n  - .zig\nmarker_files:\n  - build.zig\ninstall_check: zig version\nlint_command: zig fmt --check\n""",
        encoding='utf-8',
    )
    (tmp_path / 'build.zig').write_text('const std = @import("std");\n', encoding='utf-8')

    result = scan_environment(str(tmp_path), max_depth=3)

    assert 'zig' in result
    assert result['zig'][0]['language'] == 'zig'

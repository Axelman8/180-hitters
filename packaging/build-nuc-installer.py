"""Generate one downloadable shell script; Python is embedded, not fetched later."""
from pathlib import Path


def build(output):
    source = Path(__file__).with_name('nuc-setup.py').read_text(encoding='utf-8')
    header = '''#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" != --check && "${1:-}" != --help ]] && ! command -v python3 >/dev/null; then
  command -v apt-get >/dev/null || { echo 'Ubuntu/Debian met apt is nodig.' >&2; exit 1; }
  sudo apt-get update
  sudo apt-get install -y python3
fi
command -v python3 >/dev/null || { echo 'Python 3.10+ is nodig.' >&2; exit 1; }
hitters_setup_dir=$(mktemp -d)
trap 'rm -f -- "$hitters_setup_dir/setup.py"; rmdir -- "$hitters_setup_dir"' EXIT
cat >"$hitters_setup_dir/setup.py" <<'HITTERS_NUC_SETUP_PYTHON'
'''
    output = Path(output);output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header + source + '\nHITTERS_NUC_SETUP_PYTHON\npython3 "$hitters_setup_dir/setup.py" "$@"\n', encoding='utf-8', newline='\n')
    output.chmod(0o755)
    return output


if __name__ == '__main__':
    import sys
    print(build(sys.argv[1] if len(sys.argv) > 1 else '180-Hitters-NUC-install.sh'))

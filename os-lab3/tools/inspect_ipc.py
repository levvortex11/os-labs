"""Capture actual named objects and mappings while a pair is alive."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='os-lab3-inspect-') as folder:
    p = subprocess.Popen([str(root / 'parent'), str(root / 'child')], cwd=folder,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        p.stdin.write(b'result.txt\n')
        p.stdin.flush()
        deadline = time.monotonic() + 5
        while not (Path(folder) / 'result.txt').exists():
            if p.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError('pair did not start')
            time.sleep(.01)
        kid = int(Path(f'/proc/{p.pid}/task/{p.pid}/children').read_text().split()[0])
        names = sorted(f.name for f in Path('/dev/shm').iterdir()
                       if f.name.startswith((f'oslab3_{p.pid}_', f'sem.oslab3_{p.pid}_')))
        assert len(names) == 3
        mappings = {str(pid): [line for line in Path(f'/proc/{pid}/maps').read_text().splitlines()
                              if f'oslab3_{p.pid}_' in line and line.split()[-1].endswith('_m')]
                    for pid in (p.pid, kid)}
        assert all(len(lines) == 1 and 'rw-s' in lines[0] for lines in mappings.values())
        inodes = {lines[0].split()[4] for lines in mappings.values()}
        assert len(inodes) == 1
        data = dict(parent_pid=p.pid, child_pid=kid, objects=names, mappings=mappings,
                    filesystem=subprocess.check_output(['stat', '-f', '-c', '%T', '/dev/shm'], text=True).strip())
        p.stdin.close()
        assert p.wait(timeout=5) == 0, p.stderr.read()
        assert all(not (Path('/dev/shm') / name).exists() for name in names)
        data['removed_after_exit'] = True
        (root / 'report/ipc_demo.json').write_text(json.dumps(data, indent=2) + '\n')
        print(json.dumps(data, indent=2))
    finally:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=5)
        p.stdin.close()
        p.stdout.close()
        p.stderr.close()

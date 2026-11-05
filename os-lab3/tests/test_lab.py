"""Integration tests: run the real parent and child processes."""
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import signal
import time
import platform

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = '.exe' if os.name == 'nt' else ''
PARENT = Path(os.environ.get('LAB_PARENT', ROOT / ('parent' + SUFFIX)))
CHILD = Path(os.environ.get('LAB_CHILD', ROOT / ('child' + SUFFIX)))
RESULTS = []

def ipc_names(pid):
    return {p.name for p in Path('/dev/shm').iterdir()
            if p.name.startswith((f'oslab3_{pid}_', f'sem.oslab3_{pid}_'))}


def wait_until(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError('condition timed out')


def record(name):
    RESULTS.append({'name': name, 'passed': True})
    print('PASS:', name)


def child_pid(parent):
    return int(Path(f'/proc/{parent}/task/{parent}/children').read_text().split()[0])


def not_running(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().split()[2] == 'Z'
    except FileNotFoundError:
        return True


def run_case(name, commands, expected, success=True, diagnostic=None,
             filename='result.txt', child=None):
    before = {p.name for p in Path('/dev/shm').iterdir()
              if p.name.startswith(('oslab3_', 'sem.oslab3_'))}
    with tempfile.TemporaryDirectory(prefix='os-lab3-') as folder:
        process = subprocess.run(
            [str(PARENT), str(child or CHILD)], cwd=folder,
            input=filename.encode() + b'\n' + commands,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        output_path = Path(folder) / filename
        actual = output_path.read_bytes() if output_path.is_file() else None
        assert actual == expected, (name, actual, expected, process.stderr)
        assert (process.returncode == 0) == success, (name, process.returncode, process.stderr)
        assert process.stdout == b'', (name, process.stdout)
        if diagnostic:
            assert diagnostic.encode() in process.stderr, (name, process.stderr)
        after = {p.name for p in Path('/dev/shm').iterdir()
                 if p.name.startswith(('oslab3_', 'sem.oslab3_'))}
        assert not after.difference(before), after.difference(before)
        RESULTS.append({'name': name, 'passed': True,
                        'exit_code': process.returncode,
                        'stderr': process.stderr.decode(errors='replace').strip()})
        print('PASS:', name)


def interactive_zero():
    # Keep stdin OPEN. Parent must notice child termination via shared-memory acknowledgement.
    with tempfile.TemporaryDirectory(prefix='os-lab3-') as folder:
        p = subprocess.Popen([str(PARENT), str(CHILD)], cwd=folder,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
        try:
            p.stdin.write(b'result.txt\n100 2\n9 0\n')
            p.stdin.flush()
            code = p.wait(timeout=10)
            assert code != 0
            assert (Path(folder) / 'result.txt').read_bytes() == b'50\n'
            assert b'Division by zero' in p.stderr.read()
            assert not ipc_names(p.pid)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stdin.close()
            p.stdout.close()
            p.stderr.close()
    RESULTS.append({'name': 'zero with stdin still open', 'passed': True,
                    'exit_code': code})
    print('PASS: zero with stdin still open')


def concurrent_instances():
    with tempfile.TemporaryDirectory(prefix='os-lab3-parallel-') as folder:
        processes = []
        try:
            all_names = set()
            for i in range(12):
                path = Path(folder) / f'result-{i}.txt'
                p = subprocess.Popen([str(PARENT), str(CHILD)], cwd=folder,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
                processes.append((p, path, i))
                p.stdin.write(f'{path.name}\n{100 + i} 2\n'.encode())
                p.stdin.flush()
                expected = f'{(100+i)//2}\n'.encode()
                wait_until(lambda: path.exists() and path.read_bytes() == expected)
                names = ipc_names(p.pid)
                assert len(names) == 3, names
                assert not all_names.intersection(names)
                all_names.update(names)
                kid = child_pid(p.pid)
                for pid in (p.pid, kid):
                    mappings = Path(f'/proc/{pid}/maps').read_text()
                    assert 'rw-s' in mappings and f'oslab3_{p.pid}_' in mappings
                for name in names:
                    assert (Path('/dev/shm') / name).stat().st_mode & 0o777 == 0o600
            assert len(all_names) == 36
            for p, path, i in processes:
                p.stdin.close()
                assert p.wait(timeout=10) == 0, p.stderr.read()
                assert path.read_bytes() == f'{(100+i)//2}\n'.encode()
                assert not ipc_names(p.pid)
        finally:
            for p, _, _ in processes:
                if p.poll() is None:
                    p.terminate()
                    p.wait(timeout=5)
                p.stdin.close()
                p.stdout.close()
                p.stderr.close()
    record('12 concurrent pairs: unique names, shared mappings, permissions, cleanup')


def peer_failure(which):
    with tempfile.TemporaryDirectory(prefix='os-lab3-peer-') as folder:
        p = subprocess.Popen([str(PARENT), str(CHILD)], cwd=folder,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
        kid = None
        try:
            p.stdin.write(b'result.txt\n')
            p.stdin.flush()
            wait_until(lambda: (Path(folder) / 'result.txt').exists())
            kid = child_pid(p.pid)
            if which == 'child':
                os.kill(kid, signal.SIGKILL)
            elif which == 'parent SIGTERM':
                p.terminate()
            else:
                p.kill()
            assert p.wait(timeout=5) != 0
            wait_until(lambda: not ipc_names(p.pid))
            wait_until(lambda: not_running(kid))
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(timeout=5)
            if kid is not None and not not_running(kid):
                os.kill(kid, signal.SIGKILL)
            p.stdin.close()
            p.stdout.close()
            p.stderr.close()
    record(which + ': no hang and no leaked IPC names')


def extra_cases():
    run_case('integer split across shared-memory blocks', b' '*4094 + b'-2147483648 1\n', b'-2147483648\n')
    with tempfile.TemporaryDirectory(prefix='os-lab3-blank-') as folder:
        p = subprocess.run([str(PARENT), str(CHILD)], cwd=folder,
                           input=b'\n\nresult.txt\n12 2\n', capture_output=True, timeout=5)
        assert p.returncode == 0 and (Path(folder) / 'result.txt').read_bytes() == b'6\n'
    record('blank lines before filename')
    p = subprocess.run([str(CHILD), 'unused.txt', '/missing_lab3_mem', '/missing_lab3_ready', '/missing_lab3_done'], capture_output=True)
    assert p.returncode != 0 and b'shm_open attach' in p.stderr
    record('child rejects absent shared-memory object')
    p = subprocess.run([str(PARENT)], input=b'x'*4096+b'\n', capture_output=True)
    assert p.returncode != 0 and b'filename' in p.stderr
    record('overlong filename rejected before IPC creation')
    p = subprocess.run([str(PARENT)], input=b'bad\x00name\n', capture_output=True)
    assert p.returncode != 0 and b'filename' in p.stderr
    record('NUL in filename rejected')
    p = subprocess.run([str(PARENT), str(CHILD)], input=b'/dev/full\n10 2\n', capture_output=True, timeout=5)
    assert p.returncode != 0 and b'write file' in p.stderr
    record('output write error stops both processes')


def audit_binary():
    for binary in (PARENT, CHILD):
        symbols = subprocess.check_output(['nm', '-u', str(binary)], text=True)
        names = {s.split()[-1].split('@')[0] for s in symbols.splitlines()}
        assert not names.intersection({'pipe','pipe2','mkfifo','printf','fprintf','malloc','calloc','strtol','strerror'})
        assert {'shm_open','mmap','sem_open','sem_timedwait','sem_post'}.issubset(names)
    record('binary audit: named shared memory and semaphores, no pipe IPC')

def main():
    run_case('sequential integer division', b'100 2 5\n-20 3\n7\n0 5\n',
             b'10\n-6\n7\n0\n')
    run_case('limits and signs', b'-2147483648 1\n+2147483647 -1\n-7 -2\n',
             b'-2147483648\n-2147483647\n3\n')
    run_case('whitespace and CRLF', b'  81\t3 3 \r\n20\v2\f2\n', b'9\n5\n')
    run_case('EOF without newline', b'40 2 4', b'5\n')
    run_case('empty command stream', b'', b'')
    run_case('filename with spaces', b'12 2\n', b'6\n', filename='result file.txt')
    run_case('zero stops all following commands', b'20 2\n9 0\n81 3\n',
             b'10\n', False, 'Division by zero')
    run_case('negative zero divisor', b'1 -0\n', b'', False, 'Division by zero')
    run_case('division overflow', b'-2147483648 -1\n', b'', False, 'overflow')
    run_case('positive input overflow', b'2147483648\n', b'', False, 'out of range')
    run_case('negative input overflow', b'-2147483649\n', b'', False, 'out of range')
    run_case('invalid character', b'12 x\n', b'', False, 'Invalid integer')
    run_case('bare sign', b'1 -\n', b'', False, 'sign')
    run_case('empty line', b'\n', b'', False, 'Empty command')
    run_case('embedded NUL', b'1\x00 2\n', b'', False, 'Invalid integer')
    run_case('missing output directory', b'10 2\n', None, False,
             'open output file', filename='missing/result.txt')
    run_case('exec failure', b'10 2\n', None, False, 'execv', child=ROOT/'missing-child')
    run_case('line much larger than shared block', b'42' + b' 1' * 150000 + b'\n', b'42\n')
    rng = random.Random(214)
    lines, answers = [], []
    for _ in range(1000):
        nums = [rng.randint(-2147483647, 2147483647)]
        nums.extend(rng.choice([-9, -3, -1, 1, 2, 7]) for _ in range(rng.randrange(1, 15)))
        answer = nums[0]
        for divisor in nums[1:]:
            negative = (answer < 0) != (divisor < 0)
            answer = abs(answer) // abs(divisor)
            if negative:
                answer = -answer
        lines.append(' '.join(map(str, nums)))
        answers.append(str(answer))
    run_case('1000 random commands', ('\n'.join(lines)+'\n').encode(),
             ('\n'.join(answers)+'\n').encode())
    interactive_zero()
    concurrent_instances()
    for which in ('child', 'parent SIGTERM', 'parent SIGKILL'):
        peer_failure(which)
    extra_cases()
    audit_binary()
    target = Path(os.environ.get('LAB_RESULTS', ROOT / 'tests' / 'results.json'))
    target.write_text(json.dumps({'environment': platform.platform(),
                                 'compiler': subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0],
                                 'sanitized': bool(os.environ.get('LAB_SANITIZED')),
                                 'tests': RESULTS}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(RESULTS)} tests passed')


if __name__ == '__main__':
    main()

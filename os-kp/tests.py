from pathlib import Path
import tempfile, subprocess, json, os, signal, time

exe=Path('dag').resolve()
examples=Path('examples').resolve()
count=0

def check(path,limit=4,rc=0):
    global count
    p=subprocess.run([exe,path,str(limit)],cwd=tmp,capture_output=True,text=True,timeout=3)
    assert p.returncode==rc,(path,p)
    count+=1
    return p.stdout

def example(number,kind,ext):
    graph={kind+' pool':{'capacity':2} if kind=='semaphore' else {},
           'job start':{'cmd':'true'}}
    for i in 'abc':
        graph['job '+i]={'cmd':'sleep '+('0.12' if i=='b' else '0.04'),'after':'start',
                         'barrier' if kind=='barrier' else 'resource':'pool'}
    graph['job end']={'cmd':'echo finished','after':'a' if kind=='barrier' else 'a,b,c'}
    path=examples/f'{number}.{ext}'
    if ext=='ini':
        text=''.join(f'[{k}]\n'+''.join(f'{a} = {b}\n' for a,b in v.items())+'\n' for k,v in graph.items())
    elif ext=='yaml':
        text=''.join(k+(':\n'+''.join(f'  {a}: {b}\n' for a,b in v.items()) if v else ': {}\n') for k,v in graph.items())
    else:
        text=json.dumps(graph,indent=2)+'\n'
    if not path.exists(): path.write_text(text)
    return path

with tempfile.TemporaryDirectory() as folder:
    tmp=Path(folder)
    for i,ext in enumerate(['yaml','json','ini']):
        for j,kind in enumerate(['mutex','semaphore','barrier']):
            path=example(31+3*i+j,kind,ext)
            out=check(path)
            active=peak=0
            for line in out.splitlines():
                if ' START ' in line: active+=1
                if ' DONE ' in line: active-=1
                peak=max(active,peak)
            assert peak==j+1 and active==0,out
            assert all(out.index('DONE '+k+' ') < out.index('START end ') for k in 'abc')
    assert 'sum=12 max=7' in check(examples/'data.ini')
    assert 'sum=12 max=7' in check(examples/'data.yaml')
    assert 'CANCEL slow' in check(examples/'error.yaml',rc=1)
    assert not check(examples/'cycle.yaml',rc=2)
    special=tmp/'extra.yaml'
    special.write_text((examples/'32.yaml').read_text() + """
semaphore other:
  capacity: 1
job d:
  cmd: sleep 0.02
  after: start
  resource: other
""")
    log=check(special)
    assert log.index('START d') < log.index('DONE a') < log.index('START c')
    special.write_text('semaphore x:\n  capacity: 0\njob a:\n  cmd: true')
    assert not check(special,rc=2)
    assert 'CANCEL slow' in check(examples/'error.ini',rc=1)
    assert not check(examples/'cycle.ini',rc=2)
    assert not check(examples/'data.ini',0,2)
    for limit in [1,2]:
        out=check(examples/'39.ini',limit)
        assert out.index('DONE a') < out.index('START '+('b' if limit==1 else 'c')),out
    path=tmp/'input.ini'
    for text in ['', '[job a]\ncmd=true\n[job b]\ncmd=true',
                 '[job a]\ncmd=true\nafter=x', '[job a]\ncmd=true\nresource=x',
                 '[job a]\ncmd=true\nbarrier=x','[job a]\ncmd=true\ncmd=false',
                 '[semaphore s]\ncapacity=0\n[job a]\ncmd=true',
                 '[barrier x]\n[job a]\ncmd=true\nbarrier=x\n[job b]\ncmd=true\nafter=a\nbarrier=x',
                 '[job a]\ncmd=true\n[job b]\ncmd=true\nafter=a,c\n[job c]\ncmd=true\nafter=b\n[job d]\ncmd=true\nafter=c']:
        path.write_text(text)
        assert not check(path,rc=2)
    path.write_text('[job a]\ncmd=true\n[job b]\ncmd=true\n[job c]\ncmd=true\nafter=a,b')
    assert 'DONE c' in check(path)
    path.write_text('[job a]\ncmd=kill -TERM $$')
    assert 'FAIL a' in check(path,rc=1)
    path.write_text('[job a]\ncmd=sleep 20 & echo $! > child; wait')
    p=subprocess.Popen([exe,path,'1'],cwd=tmp,stdout=subprocess.PIPE)
    for _ in range(100):
        if (tmp/'child').exists() and (tmp/'child').read_text().strip(): break
        time.sleep(.01)
    p.send_signal(signal.SIGINT)
    assert p.wait(timeout=2)==1
    assert not Path('/proc/'+(tmp/'child').read_text().strip()).exists()
    count+=1
print(count,'scenarios passed')

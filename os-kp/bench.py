from pathlib import Path
import tempfile, subprocess, time, statistics, json, platform, yaml

def workload(kind):
    graph = {"job start": {"cmd":"true"}}
    if kind:
        graph[kind+" pool"] = {"capacity":2} if kind=="semaphore" else {}
    for i in range(8):
        job = {"cmd":"sleep 0.1", "after":"start"}
        if kind:
            job["resource"]="pool"
        graph["job t"+str(i)]=job
    graph["job end"]={"cmd":"true","after":" ".join("t"+str(i) for i in range(8))}
    return graph

rows=[]
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"graph.yaml"
    for limit,kind in [(1,''),(2,''),(4,''),(8,''),(8,'mutex'),(8,'semaphore')]:
        path.write_text(yaml.safe_dump(workload(kind)))
        times=[]
        for _ in range(5):
            t=time.perf_counter()
            subprocess.run(['./dag',path,str(limit)],stdout=subprocess.DEVNULL,check=True)
            times.append(round((time.perf_counter()-t)*1000,2))
        median=statistics.median(times)
        row=[limit,kind or '-',times,median,round((rows[0][3] if rows else median)/median,2)]
        print(row,flush=True)
        rows.append(row)
Path('results.json').write_text(json.dumps(dict(system=platform.release(),rows=rows),indent=2))

"""Local feasibility simulator: SQLite durable jobs, synthetic inference, process workers."""
import argparse, sqlite3, time, multiprocessing as mp, tempfile, pathlib, platform, sys, json, os

def connect(path):
    c=sqlite3.connect(path, timeout=30, isolation_level=None)
    c.execute('PRAGMA busy_timeout=30000')
    return c

def init(path,n):
    with connect(path) as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE jobs(id INTEGER PRIMARY KEY, state TEXT DEFAULT 'pending', owner TEXT);
        CREATE TABLE results(id INTEGER, model TEXT, prediction TEXT, PRIMARY KEY(id,model));
        CREATE TABLE attempts(id INTEGER, worker TEXT, outcome TEXT);
        ''')
        c.executemany('INSERT INTO jobs(id) VALUES (?)', [(i,) for i in range(1,n+1)])

def worker(path,name,crash=False):
    c=connect(path)
    while True:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute("SELECT id FROM jobs WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
        if not row:
            c.commit(); break
        i=row[0]
        c.execute("UPDATE jobs SET state='claimed',owner=? WHERE id=?",(name,i))
        old=c.execute("SELECT prediction FROM results WHERE id=? AND model='SIM1'",(i,)).fetchone()
        c.execute('INSERT INTO attempts VALUES (?,?,?)',(i,name,'reused' if old else 'started'))
        c.commit()
        if not old:
            time.sleep(.02) # simulated inference, not a trained model
            prediction=json.dumps({'synthetic':True,'value':i%2})
            c.execute('BEGIN IMMEDIATE')
            c.execute("INSERT INTO results VALUES (?,'SIM1',?) ON CONFLICT DO NOTHING",(i,prediction))
            c.execute("UPDATE attempts SET outcome='saved' WHERE id=? AND worker=?",(i,name))
            c.commit()
        if crash: os._exit(17) # deliberate process exit after result commit, before simulated ack
        c.execute("UPDATE jobs SET state='completed' WHERE id=?",(i,))
    c.close()

def recover(path,name):
    with connect(path) as c:
        return c.execute("UPDATE jobs SET state='pending',owner=NULL WHERE state='claimed' AND owner=?",(name,)).rowcount

def snapshot(path):
    with connect(path) as c:
        return {'states':dict(c.execute('SELECT state,count(*) FROM jobs GROUP BY state')), 'results':c.execute('SELECT count(*) FROM results').fetchone()[0], 'attempts':c.execute('SELECT * FROM attempts ORDER BY rowid').fetchall(), 'predictions':c.execute('SELECT * FROM results ORDER BY id').fetchall()}

def run(n,workers,adverse=False):
    with tempfile.TemporaryDirectory() as d:
        path=str(pathlib.Path(d)/'jobs.db'); start=time.perf_counter(); init(path,n)
        if adverse:
            p=mp.Process(target=worker,args=(path,'W1',True)); p.start(); p.join(10)
            assert p.exitcode==17, p.exitcode
            before=snapshot(path); recovery_start=time.perf_counter(); reset=recover(path,'W1')
            print('crash_exit=',p.exitcode,'before=',json.dumps(before),'reset=',reset)
            assert reset==1 and before['results']==1 and before['states']=={'claimed':1}
        ps=[mp.Process(target=worker,args=(path,f'W{i+2}' if adverse else f'W{i+1}')) for i in range(workers)]
        for p in ps:p.start()
        for p in ps:
            p.join(15)
            if p.is_alive():p.terminate();p.join();raise RuntimeError('worker timeout')
            assert p.exitcode==0,p.exitcode
        elapsed=time.perf_counter()-start; after=snapshot(path)
        assert after['states']=={'completed':n} and after['results']==n
        if adverse:
            assert after['predictions']==before['predictions'] and after['attempts']==[(1,'W1','saved'),(1,'W2','reused')]
            print('recovery_seconds=',round(time.perf_counter()-recovery_start,6))
        print('workers=',workers,'jobs=',n,'seconds=',round(elapsed,6),'snapshot=',json.dumps(after))
        return elapsed

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('mode',choices=['test','benchmark']); a=parser.parse_args()
    print('environment:',sys.version,platform.platform(),'cpu_count=',os.cpu_count(),'sqlite=',sqlite3.sqlite_version)
    if a.mode=='test':
        run(10,2); run(1,1,True); print('PASS: normal and simulated lost-ack tests')
    else:
        import statistics
        times={1:[],2:[]}
        for order in [(1,2),(2,1),(1,2)]:
            for w in order:times[w].append(run(20,w))
        print('summary_seconds=',json.dumps({w:{'runs':v,'median':statistics.median(v),'jobs_per_second':20/statistics.median(v)} for w,v in times.items()}))

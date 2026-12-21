import argparse, sqlite3, multiprocessing as mp, time, json, os, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def connect(path):
    return sqlite3.connect(path, timeout=30)

def log(msg): print(msg, flush=True)

def worker(path, name, crash):
    db=connect(path)
    while True:
        db.execute('BEGIN IMMEDIATE')
        job=db.execute("SELECT id, model, path FROM jobs WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
        if not job:
            active=db.execute("SELECT count(*) FROM jobs WHERE state='processing'").fetchone()[0]; db.commit()
            if active: time.sleep(.05); continue
            return
        i,m,p=job
        db.execute("UPDATE jobs SET state='processing', owner=? WHERE id=?",(name,i))
        a=db.execute("INSERT INTO attempts(image_id,worker,outcome) VALUES(?,?,'started')",(i,name)).lastrowid
        saved=db.execute('SELECT prediction FROM results WHERE id=? AND model=?',(i,m)).fetchone()
        db.commit(); log(f'{name}: claimed {i}')
        if crash=='pre' and i=='IMG-017': os._exit(16)
        if not saved:
            try:
                raw=(ROOT/p).read_bytes()
                # Validate the bundled PPM sample format, not general image formats.
                magic,w,h,maxval,*pixels=raw.split()
                if magic!=b'P3' or int(w)<=0 or int(h)<=0 or int(maxval)!=255 or len(pixels)!=int(w)*int(h)*3 or any(not 0<=int(x)<=255 for x in pixels): raise ValueError()
            except (OSError,ValueError):
                with db:
                    db.execute("UPDATE jobs SET state='failed',error='IMAGE_READ_OR_DECODE_ERROR',owner=NULL WHERE id=?",(i,))
                    db.execute("UPDATE attempts SET outcome='failed' WHERE attempt_id=?",(a,))
                log(f'{name}: {i} failed'); continue
            time.sleep(.15)
            b=hashlib.sha256(raw).digest()[0]
            pred=json.dumps(dict(shoulder=bool(b&1),gore_area=bool(b&2),viable=bool(b&4)))
            with db:
                db.execute('INSERT OR IGNORE INTO results VALUES(?,?,?)',(i,m,pred))
                db.execute("UPDATE attempts SET outcome='saved' WHERE attempt_id=?",(a,))
            log(f'{name}: committed synthetic prediction for {i}')
            if crash=='post' and i=='IMG-017': log(f'{name}: deliberate exit before simulated acknowledgment'); os._exit(17)
        with db:
            db.execute("UPDATE jobs SET state='completed',owner=NULL WHERE id=?",(i,))
            if saved: db.execute("UPDATE attempts SET outcome='reused' WHERE attempt_id=?",(a,))
        log(f'{name}: {i} '+('reused saved result' if saved else 'completed'))

def run(path, workers=2, scenario='normal'):
    start=time.monotonic(); path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists(): path.unlink()
    db=connect(path); db.executescript('''CREATE TABLE jobs(id TEXT PRIMARY KEY,model TEXT,path TEXT,state TEXT,owner TEXT,error TEXT); CREATE TABLE results(id TEXT,model TEXT,prediction TEXT,PRIMARY KEY(id,model)); CREATE TABLE attempts(attempt_id INTEGER PRIMARY KEY,image_id TEXT,worker TEXT,outcome TEXT);''')
    manifest=json.loads((ROOT/'manifest.json').read_text())
    with db:
        for j in manifest:
            p='samples/invalid.ppm' if scenario=='invalid' and j['id']=='IMG-018' else j['path']
            db.execute("INSERT INTO jobs VALUES(?,?,?,'pending',NULL,NULL)",(j['id'],'M1',p))
    # Put the crash target first for a deterministic demonstration.
    if scenario in ('pre','post'):
        # worker selection uses lexical order; hold other jobs until W1 claims target
        with db: db.execute("UPDATE jobs SET state='held' WHERE id!='IMG-017'")
    ps=[mp.Process(target=worker,args=(str(path),'W1',scenario))]; ps[0].start()
    if scenario in ('pre','post'):
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            if db.execute("SELECT count(*) FROM attempts WHERE image_id='IMG-017'").fetchone()[0]: break
            time.sleep(.01)
        with db: db.execute("UPDATE jobs SET state='pending' WHERE state='held'")
    for n in range(2,workers+1):
        p=mp.Process(target=worker,args=(str(path),f'W{n}','normal')); p.start(); ps.append(p)
    recovered=set()
    while any(p.is_alive() for p in ps) or any(p.exitcode not in (None,0) and n not in recovered for n,p in enumerate(ps)):
        for n,p in enumerate(ps):
            if p.exitcode not in (None,0) and n not in recovered:
                recovered.add(n); log(f'Supervisor: W{n+1} exited ({p.exitcode}); resetting unacknowledged claim')
                with db:
                    db.execute("UPDATE attempts SET outcome='interrupted' WHERE worker=? AND outcome='started'",(f'W{n+1}',))
                    db.execute("UPDATE jobs SET state='pending',owner=NULL WHERE state='processing' AND owner=?",(f'W{n+1}',))
        time.sleep(.02)
    for p in ps: p.join()
    # A survivor normally recovers the job; fallback if all workers already exited.
    if db.execute("SELECT count(*) FROM jobs WHERE state='pending'").fetchone()[0]:
        p=mp.Process(target=worker,args=(str(path),'replacement','normal')); p.start(); p.join()
    elapsed=time.monotonic()-start
    counts=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
    results=db.execute('SELECT count(*) FROM results').fetchone()[0]
    log(f'Summary: {counts}; authoritative results={results}; elapsed={elapsed:.3f}s')
    assert counts.get('completed',0)==(19 if scenario=='invalid' else 20) and results==counts['completed']
    if scenario in ('pre','post'):
        attempts=db.execute("SELECT worker,outcome FROM attempts WHERE image_id='IMG-017' ORDER BY attempt_id").fetchall(); log(f'IMG-017 attempts: {attempts}'); assert len(attempts)==2 and attempts[-1][1]==('reused' if scenario=='post' else 'saved')
    db.close(); return elapsed

def inspect(path):
    with connect(path) as db:
        for row in db.execute('SELECT j.id,j.model,j.state,r.prediction,j.error FROM jobs j LEFT JOIN results r ON j.id=r.id AND j.model=r.model ORDER BY j.id'): print(*row,sep=' | ')
        print('\nAttempt history:')
        for row in db.execute('SELECT image_id,worker,outcome FROM attempts ORDER BY attempt_id'): print(*row,sep=' | ')

if __name__=='__main__':
    mp.freeze_support(); p=argparse.ArgumentParser(); p.add_argument('command',choices=['run','inspect','test','benchmark']); p.add_argument('--workers',type=int,choices=[1,2],default=2); p.add_argument('--scenario',choices=['normal','pre','post','invalid'],default='normal'); p.add_argument('--db',default='demo.sqlite'); a=p.parse_args()
    if a.command=='run': run(a.db,a.workers,a.scenario)
    elif a.command=='inspect': inspect(a.db)
    elif a.command=='test':
        for s in ['normal','pre','post','invalid']: run(a.db,2,s)
        print('All four scenarios passed')
    else:
        t1=run(a.db,1); t2=run(a.db,2); print(f'Synthetic speedup: {t1/t2:.2f}x')

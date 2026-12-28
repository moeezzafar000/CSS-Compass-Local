from pathlib import Path
import os, sys, socket, subprocess, time, urllib.request, webbrowser
from pymongo import MongoClient, errors
base = Path(__file__).resolve().parent.parent / 'runtime'
root = base.parent
back = root/'backend'
isolated = '--isolated' in sys.argv
runtime = base
base = runtime/'qa' if isolated else runtime
store = base/'storage' if isolated else back/'storage'
stop = base/'stop.request'
web_port, api_port, db_port = (5196, 8036, 27196) if isolated else (5189, 8029, 27129)
url = f'http://127.0.0.1:{web_port}'
api = f'http://127.0.0.1:{api_port}'
database = 'compass_test' if isolated else 'css_compass_fyp_local'
uri = f'mongodb://127.0.0.1:{db_port}/{database}'
env = dict(os.environ, COMPASS_REHEARSAL='1', MONGODB_URI=uri, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
    SEMANTIC_MODEL_ENABLED='true', OMP_NUM_THREADS='2', NEWS_FEED_URL=os.environ.get('NEWS_FEED_URL', ''), PYTHONUTF8='1',
    PYTHONDONTWRITEBYTECODE='', COMPASS_PRELOAD='1', COMPASS_API=api, ASPIRANT_ISOLATED='1' if isolated else '0',
    PYTHONPATH=str(Path(sys.executable).parents[1]/'Lib/site-packages' if isolated else back/'.venv/Lib/site-packages'), COMPASS_LOCAL_PAPERS=os.getenv('COMPASS_LOCAL_PAPERS', str(store/'papers' if (store/'papers').is_dir() else Path('D:/FYP/Data'))),
    ALLOWED_ORIGINS=url+','+api, FILE_STORAGE_DIR=str(store/'files'),
    DELETION_LEDGER_COPY=str(store/'deletion-ledger.jsonl'))
py = [sys._base_executable, '-u', '-m']
node = str(runtime/'node.exe') if (runtime/'node.exe').is_file() else 'node'
children=[]
quiet = '--quiet' in sys.argv
def open_app():
    print('Ready. Open '+url+'/login')
    if isolated:
        print('Isolated preview. Logins are in runtime/qa/storage/pilot-accounts.txt. Use Stop-Preview.cmd to finish.')
    else:
        print('Use Logins.cmd for the two passwords. Keep this window open. Use Stop-Compass.cmd to finish.')
    if not quiet: webbrowser.open(url+'/login')
def ready():
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url+'/api/v1/health/live',timeout=2) as resp:
            return resp.status==200 and b'"ok"' in resp.read()
    except OSError: return False
def spawn(args,cwd,log):
    with (base/log).open('ab') as f:
        return subprocess.Popen(args,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
def start():
    # Use the supplied, hash-pinned local syllabus if present. No PDF is distributed in Git.
    syllabus = Path.home()/'Downloads'/'1767002683737_Syllabus-for-CE-2016-and-onwards.pdf'
    if syllabus.is_file():
        env.setdefault('COMPASS_SYLLABUS', str(syllabus))
    if not (runtime/'mongod.exe').is_file():raise SystemExit('MongoDB is missing. Put mongod.exe in runtime and restart.')
    if not (root/'frontend/node_modules/vite/bin/vite.js').is_file():raise SystemExit('Run npm ci in frontend first.')
    if ready() and (base/'active').is_file() and (base/'active').read_text().strip().isdigit():
        with MongoClient(uri,serverSelectionTimeoutMS=4000) as existing:
            path = existing.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']
            if Path(path).resolve() != (base/'db').resolve():
                raise SystemExit('Another installation owns the local ports. No processes changed.')
        open_app()
        return
    for port in (db_port,api_port,web_port):
        try:
            with socket.socket() as test: test.bind(('127.0.0.1',port))
        except OSError:
            raise SystemExit(f'Port {port} is already occupied. No processes changed. If starting, wait and then open {url}.')
    stop.unlink(missing_ok=True)
    (store/'files').mkdir(parents=True, exist_ok=True)
    (base/'db').mkdir(parents=True, exist_ok=True)
    print('Starting The Aspirant. The first launch may take a few minutes.')
    mongo=spawn([str(runtime/'mongod.exe'),'--bind_ip','127.0.0.1','--port',str(db_port),'--dbpath',str(base/'db'),'--logpath',str(base/'mongo.log'),'--logappend','--wiredTigerCacheSizeGB','0.25'],base,'startup.log')
    # A first connection during mongod startup can hang on Windows. Wait for the
    # local listener before constructing the client. The PID check below is still required.
    for _ in range(100):
        if mongo.poll() is not None:
            raise SystemExit("MongoDB stopped during startup. See runtime/mongo.log.")
        try:
            with socket.create_connection(("127.0.0.1", db_port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.25)
    c=MongoClient(uri,serverSelectionTimeoutMS=10000,connectTimeoutMS=1800)
    try:
        if c.admin.command('serverStatus')['pid']!=mongo.pid or mongo.poll() is not None:
            raise SystemExit('Database owner mismatch. No changes made.')
        if not (store/'pilot-accounts.txt').exists() and c.get_default_database().list_collection_names():
            raise SystemExit('Existing database found without a login file. No accounts changed. Restore the login file.')
        if not (store/'pilot-accounts.txt').exists():
            subprocess.run(py+['scripts.pilot_setup'],cwd=back,env=env,check=True)
        if c.get_default_database().users.count_documents({})<1:
            raise SystemExit('No accounts found. No existing accounts were changed.')
        subprocess.run(py+['scripts.presentation_catalogue'],cwd=back,env=env,check=True)
        subprocess.run(py+['scripts.catalogue'],cwd=back,env=env,check=True)
        c.get_default_database().worker_state.delete_one({'_id':'worker'})
        print('Starting the API, the feedback worker and the web app...')
        children.append(spawn(py+['uvicorn','app.main:app','--host','127.0.0.1','--port',str(api_port)],back,'api.log'))
        children.append(spawn(py+['app.worker'],back,'worker.log'))
        children.append(spawn([node,'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port',str(web_port),'--strictPort'],root/'frontend','web.log'))
        for _ in range(180):
            if stop.exists():return
            if any(p.poll() is not None for p in children):raise SystemExit('A service stopped. Check runtime logs.')
            if ready():break
            time.sleep(1)
        else:raise SystemExit('Startup timed out. Check runtime logs.')
        (base/'active').write_text(str(os.getpid()))
        print("Web and database online. Feedback and search start separately. Check Administration for service status.")
        open_app()
        announced = None
        while not stop.exists():
            if announced != 'Ready':
                try:
                    status = c.get_default_database().worker_state.find_one({'_id':'worker'}) or {}
                    state = (status.get('model'), status.get('search'))
                    if state == ('Ready', 'Ready') and status.get('heartbeat_at'):
                        print('The Aspirant is ready. AI assessment and search are online.')
                        announced = 'Ready'
                    elif state != announced:
                        print('Feedback:', state[0] or 'Starting', '| Search:', state[1] or 'Starting')
                        announced = state
                except errors.PyMongoError:
                    pass
            if any(p.poll() is not None for p in children+[mongo]):raise SystemExit('A service stopped. Check runtime logs.')
            time.sleep(1)
    except KeyboardInterrupt:pass
    finally:
        (base/'active').unlink(missing_ok=True)
        for p in children:
            if p.poll() is None:p.terminate()
        for p in children:p.wait(timeout=10)
        if mongo.poll() is None:
            try:
                if c.admin.command('serverStatus')['pid']==mongo.pid:c.admin.command({'shutdown':1,'timeoutSecs':2})
            except errors.PyMongoError:pass
            try:
                mongo.wait(timeout=20)
            except subprocess.TimeoutExpired:
                # Only the child we launched, never another process on the same port.
                mongo.terminate()
                mongo.wait(timeout=10)
        c.close()
        stop.unlink(missing_ok=True)
        print('Stopped. Saved attempts are retained.')
if __name__=='__main__':start()

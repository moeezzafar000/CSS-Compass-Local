"""Read-only demonstration check. No sign-in, activity event, model download or test submission."""
import datetime as dt
from pathlib import Path
from pymongo import MongoClient, errors
from start import uri, ready, base, store, url


def main():
    if not (base / 'active').exists() or not ready():
        print('Website and API unavailable. Start this copy with Start-Pilot.cmd and wait.')
        return 1
    print('Website and API online at', url)
    with MongoClient(uri, serverSelectionTimeoutMS=4000, tz_aware=True) as client:
        path = client.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']
        if Path(path).resolve() != (base / 'db').resolve():
            print('Another database owns this port. Check which folder you opened.')
            return 1
        db = client.get_default_database()
        state = db.worker_state.find_one({'_id': 'worker'}) or {}
        beat = state.get('heartbeat_at')
        current = beat and 0 <= (dt.datetime.now(dt.UTC) - beat).total_seconds() < 45
        print('Database online. Worker heartbeat', 'current' if current else 'pending or stale')
        print('Local model', state.get('model', 'Starting'), '| Search', state.get('search', 'Preparing'))
        subjects = db.subjects.count_documents({})
        papers = db.resources.count_documents({'status': 'PUBLISHED', 'type': 'PAPER'})
        prompts = db.question_versions.count_documents({'status':'PUBLISHED', 'type':'DESCRIPTIVE',
                                                         'pilot_title':{'$exists': True}})
        print(subjects, 'subjects |', papers, 'published paper records |', prompts, 'guided questions')
        if not (store / 'pilot-accounts.txt').is_file():
            print('The local login file is missing. Check the runbook before proceeding.')
            return 1
        if (current and subjects == 6 and prompts and papers and
                state.get('model') == state.get('search') == 'Ready'):
            print('Ready for the walkthrough. Run Logins.cmd privately before sharing your screen.')
            return 0
        print('Still preparing or unavailable. Check Administration and runtime/worker.log.')
        return 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except errors.PyMongoError:
        raise SystemExit('Database unavailable. See runtime/mongo.log.')

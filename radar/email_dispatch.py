"""Use the UK repo's verified Gmail provider against the private India outbox."""
import json,os,subprocess
from pathlib import Path
from .__main__ import checkpoint
from .delivery import dispatch
from .models import stamp
from .state import State

PREVIOUS_TEST_EVENT='india-radar:gmail-api-connection-test:v1'
TEST_EVENT='india-radar:gmail-api-connection-test:v2'

def reconcile_previous_test(directory,state):
    """Hold the accepted v1 test whose Gmail ID was lost after the 2026-12-01 send."""
    row=state.db.execute('SELECT status,error,provider_id FROM outbox WHERE event_id=?',(PREVIOUS_TEST_EVENT,)).fetchone()
    if not row or row['provider_id'] or row['status'] not in ('sending','held'):
        raise RuntimeError('Unexpected v1 test state; refuse automatic reconciliation')
    if row['status']=='held' and row['error']!='gmail_accepted_checkpoint_failed_run_46638766552':
        raise RuntimeError('Different v1 hold reason; refuse automatic reconciliation')
    atica=state.db.execute("SELECT baseline_at,last_count FROM sources WHERE source_id='atica'").fetchone()
    if not atica or not atica['baseline_at'] or atica['last_count']<1:
        raise RuntimeError('Atica baseline missing; refuse reconciliation')
    historical=state.db.execute('SELECT COUNT(*) FROM outbox WHERE event_id NOT IN (?,?)',(PREVIOUS_TEST_EVENT,TEST_EVENT)).fetchone()[0]
    with state.db:
        state.db.execute("UPDATE outbox SET status='held',error='gmail_accepted_checkpoint_failed_run_46638766552' WHERE event_id=?",(PREVIOUS_TEST_EVENT,))
    proof={'run_id':os.environ.get('GITHUB_RUN_ID','local'),'previous_test':'held_no_resend',
           'gmail_result':'accepted_in_run_46638766552','atica_baseline_preserved':True,
           'historical_outbox_count':historical}
    path=Path(directory)/'india-email-reconciliation.json'
    path.write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n')
    subprocess.run(['git','add','india-email-reconciliation.json'],cwd=directory,check=True,
                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    checkpoint(directory,state)
    print(json.dumps({'event':'india_mail_reconciliation','status':'held_no_resend',
                      'atica_baseline_preserved':True,'historical_outbox_count':historical,
                      'run_id':proof['run_id']}),flush=True)
    return 0

def main(mode,send,sender,recipient):
    if mode not in ('test','deliver','reconcile'):raise ValueError('Invalid mail dispatch mode')
    directory=os.environ.get('INDIA_RADAR_STATE_DIR')
    if not directory or not (Path(directory)/'radar.sqlite').is_file() or not (Path(directory)/'.git').exists():
        raise RuntimeError('Existing checked-out private India state required')
    if mode!='reconcile' and (not sender or not recipient):raise RuntimeError('Private sender and recipient required')
    state=State(Path(directory)/'radar.sqlite')
    try:
        if mode=='reconcile':return reconcile_previous_test(directory,state)
        # An interrupted send may already have reached Gmail. Never replay it.
        with state.db:
            recovered=state.db.execute("UPDATE outbox SET status='held',error='ambiguous_after_restart' WHERE status='sending'").rowcount
        save=lambda:checkpoint(directory,state)
        if recovered:save()
        if mode=='test':
            row=state.db.execute('SELECT status FROM outbox WHERE event_id=?',(TEST_EVENT,)).fetchone()
            if row and row['status']=='sent':
                print(json.dumps({'event':'india_gmail_test','status':'already_sent','second_send':False}))
                return 0
            if row and row['status']!='pending':
                raise RuntimeError('Previous test outcome held; do not replay')
            if not row:
                payload={'title':'Gmail API connection test (no vacancy)', 'employer':'India Revenue Radar',
                         'location':'Test only','posted_at':None,'employment_type':None,
                         'source_id':'india-radar-test',
                         'url':'https://github.com/atharvakul003-cpu/india-hotel-revenue-radar-runner'}
                with state.db:
                    state.db.execute('INSERT INTO outbox(event_id,job_key,payload_json,created_at) VALUES(?,?,?,?)',
                                     (TEST_EVENT,TEST_EVENT,json.dumps(payload),stamp()))
                save()
            result=dispatch(state,save,send,sender,recipient,event_id=TEST_EVENT)
            second=dispatch(state,save,send,sender,recipient,event_id=TEST_EVENT)
            row=state.db.execute('SELECT status,error,provider_id FROM outbox WHERE event_id=?',(TEST_EVENT,)).fetchone()
            if row['status']!='sent' or not row['provider_id'] or len(result)!=1 or second:
                raise RuntimeError('India Gmail test failed; outbox status='+row['status']+' error='+str(row['error']))
            print(json.dumps({'event':'india_gmail_test','status':'accepted_by_gmail',
                              'sent':1,'second_send':False,'durable_checkpoint':True}))
            return 0
        results=dispatch(state,save,send,sender,recipient,limit=20)
        counts={status:sum(r['status']==status for r in results) for status in ('sent','pending','held')}
        print(json.dumps({'event':'india_gmail_delivery','counts':counts,'recovered_ambiguous':recovered}),flush=True)
        return 1 if counts['held'] or recovered else 0
    finally:state.close()

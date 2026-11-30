"""One-time, durable India-only Gmail SMTP connection test."""
import json,os,sys
from pathlib import Path
from .__main__ import checkpoint
from .delivery import dispatch
from .models import stamp
from .state import State

EVENT_ID='india-radar:smtp-connection-test:v1'

def main():
    directory=os.environ.get('INDIA_RADAR_STATE_DIR')
    if not directory or not (Path(directory)/'radar.sqlite').is_file():
        raise RuntimeError('Existing private India state required')
    if os.environ.get('INDIA_RADAR_DELIVERY_ENABLED')=='true' or os.environ.get('INDIA_RADAR_MONITOR_ENABLED')=='true':
        raise RuntimeError('Keep monitor and delivery gates off during the connection test')
    for key in ('INDIA_RADAR_SENDER','INDIA_RADAR_RECIPIENT','INDIA_RADAR_SMTP_APP_PASSWORD'):
        if not os.environ.get(key):raise RuntimeError(key+' secret missing')
    state=State(Path(directory)/'radar.sqlite')
    try:
        row=state.db.execute('SELECT status FROM outbox WHERE event_id=?',(EVENT_ID,)).fetchone()
        if row and row['status']=='sent':
            print(json.dumps({'event':'smtp_test','status':'already_sent','second_send':False}))
            return 0
        if row and row['status']!='pending':
            raise RuntimeError('Previous test is held or ambiguous; do not resend automatically')
        if not row:
            payload={'title':'SMTP connection test (no vacancy)', 'employer':'India Revenue Radar',
                     'location':'Test only','posted_at':None,'employment_type':None,
                     'source_id':'india-radar-test',
                     'url':'https://github.com/atharvakul003-cpu/india-hotel-revenue-radar-runner'}
            with state.db:
                state.db.execute('INSERT INTO outbox(event_id,job_key,payload_json,created_at) VALUES(?,?,?,?)',
                                 (EVENT_ID,EVENT_ID,json.dumps(payload),stamp()))
            checkpoint(directory,state)
        save=lambda:checkpoint(directory,state)
        result=dispatch(state,save,event_id=EVENT_ID)
        second=dispatch(state,save,event_id=EVENT_ID)
        status=state.db.execute('SELECT status,error FROM outbox WHERE event_id=?',(EVENT_ID,)).fetchone()
        if status['status']!='sent' or len(result)!=1 or second:
            raise RuntimeError('SMTP test incomplete; status='+status['status']+' error='+str(status['error']))
        print(json.dumps({'event':'smtp_test','status':'smtp_accepted','sent':1,'second_send':False,
                          'durable_checkpoint':True}))
        return 0
    finally:state.close()

if __name__=='__main__':sys.exit(main())

"""India alert formatting and durable outbox; sender runs in the private UK repo."""
import hashlib,json
from email.message import EmailMessage
from .models import stamp

def message(payload,event_id,sender,recipient,first_detected=None):
    msg=EmailMessage();msg['From']=sender;msg['To']=recipient
    msg['Subject']=f"[India Revenue Radar] New Vacancy — {payload['title']} — {payload['employer']} — {payload.get('location') or 'India'}"
    msg['Message-ID']='<india-radar-'+hashlib.sha256(event_id.encode()).hexdigest()+'@gmail.com>'
    msg['X-India-Revenue-Radar-Event']=hashlib.sha256(event_id.encode()).hexdigest()
    msg.set_content('\n'.join([f"Employer: {payload['employer']}",f"Title: {payload['title']}",f"Location: {payload.get('location') or 'India'}",f"Original posting date: {payload.get('posted_at') or 'Not provided'}",f"First detected: {first_detected or stamp()}",f"Employment type: {payload.get('employment_type') or 'Not provided'}",f"Source: {payload['source_id']}",'',f"Apply: {payload['url']}"]))
    return msg

def dispatch(state,checkpoint,send,sender,recipient,limit=20,event_id=None):
    """Persist a sending claim before the API call and its outcome after it."""
    if not sender or not recipient:raise RuntimeError('India sender/recipient not configured')
    if event_id:
        pending=list(state.db.execute("SELECT * FROM outbox WHERE status='pending' AND event_id=?",(event_id,)))
    else:
        pending=list(state.db.execute("SELECT * FROM outbox WHERE status='pending' ORDER BY created_at LIMIT ?",(limit,)))
    results=[]
    for row in pending:
        event=row['event_id'];payload=json.loads(row['payload_json'])
        with state.db:state.db.execute("UPDATE outbox SET status='sending' WHERE event_id=? AND status='pending'",(event,))
        checkpoint() # A failed checkpoint prevents send.
        try:
            provider_id=send(message(payload,event,sender,recipient,row['created_at']))
            if not provider_id:raise RuntimeError('Gmail returned no message ID')
        except Exception as exc:
            # Retry only classified failures that definitely happened before
            # Gmail accepted the message. All uncertain outcomes remain held.
            safe_retry=getattr(exc,'retryable',False) and not getattr(exc,'ambiguous',False)
            status='pending' if safe_retry else 'held'
            with state.db:state.db.execute("UPDATE outbox SET status=?,error=? WHERE event_id=?",(status,getattr(exc,'code',type(exc).__name__),event))
            checkpoint();results.append({'event':event,'status':status})
            break
        with state.db:state.db.execute("UPDATE outbox SET status='sent',sent_at=?,provider_id=? WHERE event_id=?",(stamp(),provider_id,event))
        checkpoint();results.append({'event':event,'status':'sent'})
    return results

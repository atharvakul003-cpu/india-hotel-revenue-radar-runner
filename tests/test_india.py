import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from radar.models import Job,Snapshot
from radar.rules import relevant,india_location,revenue_role
from radar.state import State
from radar.delivery import message,send_smtp

def job(title='Assistant Revenue Manager',location='Mumbai, India',country='IN',source='marriott',desc='Hotel pricing, forecasting, occupancy, ADR and RevPAR'):
    return Job('123',title,'https://example.org/job/123',source,'Hotel employer',location=location,country_code=country,description=desc,namespace='verified:123')

class IndiaRulesTest(unittest.TestCase):
    def test_revenue_only(self):
        self.assertTrue(relevant(job()))
        for title in ['Sales Manager','Reservations Executive','Revenue Accounting Manager','Director of Revenue','Front Office Manager','Food and Beverage Revenue Manager']:
            with self.subTest(title=title):self.assertFalse(relevant(job(title=title)))
    def test_geography(self):
        for loc,country in [('London, UK','GB'),('Dubai, UAE',''),('Remote, global',''),('Colombo, Sri Lanka','LK')]:
            with self.subTest(loc=loc):self.assertFalse(relevant(job(location=loc,country=country)))
        self.assertTrue(relevant(job(location='Remote, India',country='')))
    def test_distribution_requires_duties(self):
        self.assertFalse(relevant(job(title='Distribution Executive',desc='OTA reservation uploads')))
        self.assertTrue(relevant(job(title='Distribution Revenue Analyst',desc='Hotel dynamic pricing, forecasting, occupancy and RevPAR strategy')))

class StateTest(unittest.TestCase):
    def test_quiet_baseline_repeat_and_new_alert(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'india.sqlite'
            s=State(path)
            source={'id':'marriott'}
            snap=Snapshot([job()],1,1,True)
            self.assertEqual(s.ingest(source,snap)['queued'],0)
            self.assertEqual(s.ingest(source,snap)['queued'],0)
            new=job();new.external_id='124';new.url='https://example.org/job/124';new.namespace='verified:124'
            result=s.ingest(source,Snapshot([job(),new],2,1,True))
            self.assertEqual(result['queued'],1)
            self.assertEqual(s.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],1)
            s.close()
            s=State(path)
            self.assertEqual(s.ingest(source,Snapshot([job(),new],2,1,True))['queued'],0)
            self.assertEqual(s.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],1)
            s.close()
    def test_failure_does_not_erase_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            s=State(Path(directory)/'state.sqlite');source={'id':'marriott'}
            s.ingest(source,Snapshot([job()],1,1,True));s.fail(source,'temporary')
            self.assertEqual(s.db.execute('SELECT baseline_at FROM sources').fetchone()[0] is None,False)
            self.assertEqual(s.db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0],1)
            with self.assertRaises(ValueError):s.ingest(source,Snapshot([],1,1,False))
            self.assertEqual(s.db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0],1)
            s.close()
    def test_email_identity(self):
        m=message(job().to_dict(),'verified:123:123','sender@example.org','recipient@example.org')
        self.assertIn('[India Revenue Radar]',m['Subject'])
        self.assertIn('example.org/job/123',m.get_content())
        self.assertEqual(m['X-India-Revenue-Radar-Event'],__import__('hashlib').sha256(b'verified:123:123').hexdigest())

    def test_smtp_uses_tls_and_app_password(self):
        smtp=MagicMock()
        smtp.__enter__.return_value.send_message.return_value={}
        env={'INDIA_RADAR_SENDER':'sender@gmail.com','INDIA_RADAR_SMTP_APP_PASSWORD':'example-app-password'}
        with patch.dict(os.environ,env),patch('radar.delivery.smtplib.SMTP',return_value=smtp) as connect:
            self.assertEqual(send_smtp(message(job().to_dict(),'event','sender@gmail.com','recipient@example.org')),'smtp_accepted')
        connect.assert_called_once_with('smtp.gmail.com',587,timeout=30)
        client=smtp.__enter__.return_value
        client.starttls.assert_called_once()
        client.login.assert_called_once_with('sender@gmail.com','example-app-password')
        self.assertEqual(client.send_message.call_args.kwargs['to_addrs'],['recipient@example.org'])

    def test_connection_test_only_sends_once_across_reruns(self):
        from radar.smtp_test import main,EVENT_ID
        with tempfile.TemporaryDirectory() as directory:
            state=State(Path(directory)/'radar.sqlite');state.close()
            env={'INDIA_RADAR_STATE_DIR':directory,'INDIA_RADAR_DELIVERY_ENABLED':'false',
                 'INDIA_RADAR_MONITOR_ENABLED':'false','INDIA_RADAR_SENDER':'sender@gmail.com',
                 'INDIA_RADAR_RECIPIENT':'recipient@example.org','INDIA_RADAR_SMTP_APP_PASSWORD':'example-app-password'}
            with patch.dict(os.environ,env),patch('radar.smtp_test.checkpoint') as checkpoint,patch('radar.delivery.send_mail',return_value='smtp_accepted') as send:
                self.assertEqual(main(),0)
                self.assertEqual(main(),0)
                send.assert_called_once()
                self.assertGreaterEqual(checkpoint.call_count,3)
            state=State(Path(directory)/'radar.sqlite')
            self.assertEqual(state.db.execute('SELECT status FROM outbox WHERE event_id=?',(EVENT_ID,)).fetchone()[0],'sent')
            state.close()

    def test_uncertain_smtp_failure_is_held_without_retry(self):
        from radar.smtp_test import main,EVENT_ID
        with tempfile.TemporaryDirectory() as directory:
            state=State(Path(directory)/'radar.sqlite');state.close()
            env={'INDIA_RADAR_STATE_DIR':directory,'INDIA_RADAR_DELIVERY_ENABLED':'false',
                 'INDIA_RADAR_MONITOR_ENABLED':'false','INDIA_RADAR_SENDER':'sender@gmail.com',
                 'INDIA_RADAR_RECIPIENT':'recipient@example.org','INDIA_RADAR_SMTP_APP_PASSWORD':'example-app-password'}
            with patch.dict(os.environ,env),patch('radar.smtp_test.checkpoint'),patch('radar.delivery.send_mail',side_effect=OSError('ambiguous network response')) as send:
                with self.assertRaisesRegex(RuntimeError,'held'):
                    main()
                with self.assertRaisesRegex(RuntimeError,'held'):
                    main()
                send.assert_called_once()
            state=State(Path(directory)/'radar.sqlite')
            self.assertEqual(state.db.execute('SELECT status FROM outbox WHERE event_id=?',(EVENT_ID,)).fetchone()[0],'held')
            state.close()

if __name__=='__main__':unittest.main()

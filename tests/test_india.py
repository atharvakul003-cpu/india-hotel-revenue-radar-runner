import json,os,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from radar.models import Job,Snapshot
from radar.rules import relevant,india_location,revenue_role
from radar.state import State
from radar.delivery import message,dispatch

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

class NewSourceContractTest(unittest.TestCase):
    def test_nile_complete_pages_and_identity_guard(self):
        from radar.adapters.nile import NileAdapter
        source={'id':'nile','source_id':'nile','name':'NILE Hospitality','listing_url':'https://careersatnile.com/careers/jobs','api_hosts':['baikalsphere.com']}
        def row(i):return {'slug':f'job-{i:05d}','title':'Revenue Analyst' if i==50 else 'Chef','posted_at':'2026-12-01T00:00:00Z'}
        pages=[{'success':True,'data':{'page':1,'limit':50,'total':51,'jobs':[row(i) for i in range(50)]}},
               {'success':True,'data':{'page':2,'limit':50,'total':51,'jobs':[row(50)]}},
               {'success':True,'data':{'page':1,'limit':50,'total':51,'jobs':[row(i) for i in range(50)]}}]
        client=Mock();client.get.side_effect=[json.dumps(x) for x in pages]
        snap=NileAdapter(source,client).fetch()
        self.assertEqual((snap.expected_count,len(snap.jobs),snap.pages),(51,51,3))
        self.assertEqual(snap.jobs[-1].external_id,'job-00050')
        pages[1]['data']['jobs'][0]=row(0)
        client.get.side_effect=[json.dumps(x) for x in pages]
        with self.assertRaisesRegex(Exception,'repeated'):NileAdapter(source,client).fetch()

    def test_aman_absent_india_requires_complete_stable_country_facet(self):
        from radar.adapters.aman_workday import AmanWorkdayAdapter
        source={'id':'aman','source_id':'aman','name':'Aman','listing_url':'https://aman.wd103.myworkdayjobs.com/AmanGroupExternal'}
        def payload(total=2):return {'total':total,'jobPostings':[{},{}],
            'facets':[{'facetParameter':'locationMainGroup','values':[{'facetParameter':'locationCountry','values':[
                {'descriptor':'Sri Lanka','id':'lk','count':2}]}]}]}
        client=Mock();client.request.side_effect=[json.dumps(payload()),json.dumps(payload())]
        snap=AmanWorkdayAdapter(source,client).fetch()
        self.assertEqual((snap.expected_count,snap.pages,len(snap.jobs)),(0,2,0))
        client.request.side_effect=[json.dumps(payload()),json.dumps(payload(3))]
        with self.assertRaisesRegex(Exception,'count or page length'):AmanWorkdayAdapter(source,client).fetch()

    def test_aman_nonzero_india_filter_and_detail_identity(self):
        from radar.adapters.aman_workday import AmanWorkdayAdapter
        source={'id':'aman','source_id':'aman','name':'Aman','listing_url':'https://aman.wd103.myworkdayjobs.com/AmanGroupExternal'}
        row={'title':'Revenue Manager','externalPath':'/job/Mumbai-India/Revenue-Manager_JR105585','locationsText':'Mumbai, India'}
        facet={'total':1,'jobPostings':[row],'facets':[{'facetParameter':'locationMainGroup','values':[
            {'facetParameter':'locationCountry','values':[{'descriptor':'India','id':'in-id','count':1}]}]}]}
        filtered={'total':1,'jobPostings':[row]}
        client=Mock();client.request.side_effect=[json.dumps(facet),json.dumps(filtered),json.dumps(facet)]
        snap=AmanWorkdayAdapter(source,client).fetch()
        self.assertEqual((snap.expected_count,snap.jobs[0].external_id),(1,'JR105585'))
        self.assertEqual(client.request.call_args_list[1].kwargs['body']['appliedFacets'],{'locationCountry':['in-id']})
        client.get.return_value=json.dumps({'jobPostingInfo':{'jobReqId':'JR105585','title':'Revenue Manager',
            'country':{'descriptor':'India'},'jobDescription':'Hotel pricing and RevPAR'}})
        enriched=AmanWorkdayAdapter(source,client).enrich(snap.jobs[0])
        self.assertEqual(enriched.detail_status,'feed_verified')

class StateTest(unittest.TestCase):
    def test_accepted_previous_test_is_held_and_new_test_replays_zero(self):
        from radar.email_dispatch import main,PREVIOUS_TEST_EVENT,TEST_EVENT
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);remote=root/'remote.git';state_dir=root/'state';fresh=root/'fresh'
            subprocess.run(['git','init','--bare','-q',str(remote)],check=True)
            subprocess.run(['git','init','-q','-b','radar-state',str(state_dir)],check=True)
            subprocess.run(['git','remote','add','origin',str(remote)],cwd=state_dir,check=True)
            db=State(state_dir/'radar.sqlite')
            with db.db:
                db.db.execute("INSERT INTO sources(source_id,baseline_at,last_count) VALUES('atica','2026-11-30',12)")
                db.db.execute("INSERT INTO outbox(event_id,job_key,payload_json,status,created_at) VALUES(?,?,?,'sending','2026-12-01')",(PREVIOUS_TEST_EVENT,PREVIOUS_TEST_EVENT,'{}'))
            db.close()
            send=Mock(return_value='gmail-id-for-v2')
            with patch.dict(os.environ,{'INDIA_RADAR_STATE_DIR':str(state_dir)}):
                self.assertEqual(main('reconcile',send,None,None),0)
            send.assert_not_called()
            subprocess.run(['git','clone','-q','-b','radar-state',str(remote),str(fresh)],check=True)
            with patch.dict(os.environ,{'INDIA_RADAR_STATE_DIR':str(fresh)}):
                self.assertEqual(main('test',send,'sender@example.org','recipient@example.org'),0)
                self.assertEqual(main('test',send,'sender@example.org','recipient@example.org'),0)
            send.assert_called_once()
            db=State(fresh/'radar.sqlite')
            self.assertEqual(db.db.execute('SELECT status FROM outbox WHERE event_id=?',(PREVIOUS_TEST_EVENT,)).fetchone()[0],'held')
            self.assertEqual(db.db.execute('SELECT status FROM outbox WHERE event_id=?',(TEST_EVENT,)).fetchone()[0],'sent')
            self.assertEqual(db.db.execute("SELECT last_count FROM sources WHERE source_id='atica'").fetchone()[0],12)
            db.close()

    def test_live_sqlite_connection_survives_multiple_private_checkpoints(self):
        from radar.__main__ import checkpoint
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);remote=root/'remote.git';state_dir=root/'state';fresh=root/'fresh'
            subprocess.run(['git','init','--bare','-q',str(remote)],check=True)
            subprocess.run(['git','init','-q','-b','radar-state',str(state_dir)],check=True)
            subprocess.run(['git','remote','add','origin',str(remote)],cwd=state_dir,check=True)
            db=State(state_dir/'radar.sqlite')
            with db.db:
                db.db.execute("INSERT INTO sources(source_id,baseline_at,last_count) VALUES('atica','2026-11-30',12)")
                db.db.execute("INSERT INTO outbox(event_id,job_key,payload_json,created_at) VALUES('test','test','{}','2026-12-01')")
            checkpoint(state_dir,db)
            with db.db:db.db.execute("UPDATE outbox SET status='sending' WHERE event_id='test'")
            checkpoint(state_dir,db)
            with db.db:db.db.execute("UPDATE outbox SET status='sent',provider_id='gmail-id' WHERE event_id='test'")
            checkpoint(state_dir,db)
            db.close()
            subprocess.run(['git','clone','-q','-b','radar-state',str(remote),str(fresh)],check=True)
            copy=State(fresh/'radar.sqlite')
            self.assertEqual(tuple(copy.db.execute("SELECT status,provider_id FROM outbox WHERE event_id='test'").fetchone()),('sent','gmail-id'))
            self.assertEqual(tuple(copy.db.execute("SELECT baseline_at,last_count FROM sources WHERE source_id='atica'").fetchone()),('2026-11-30',12))
            copy.close()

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

    def test_connection_test_only_sends_once_across_reruns(self):
        from radar.email_dispatch import main,TEST_EVENT
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory)/'.git').mkdir()
            state=State(Path(directory)/'radar.sqlite');state.close()
            with patch.dict(os.environ,{'INDIA_RADAR_STATE_DIR':directory}),patch('radar.email_dispatch.checkpoint') as checkpoint:
                send=Mock(return_value='gmail-message-id')
                self.assertEqual(main('test',send,'sender@gmail.com','recipient@example.org'),0)
                self.assertEqual(main('test',send,'sender@gmail.com','recipient@example.org'),0)
                send.assert_called_once()
                self.assertGreaterEqual(checkpoint.call_count,3)
            state=State(Path(directory)/'radar.sqlite')
            self.assertEqual(state.db.execute('SELECT status FROM outbox WHERE event_id=?',(TEST_EVENT,)).fetchone()[0],'sent')
            state.close()

    def test_uncertain_gmail_failure_is_held_without_retry(self):
        from radar.email_dispatch import main,TEST_EVENT
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory)/'.git').mkdir()
            state=State(Path(directory)/'radar.sqlite');state.close()
            with patch.dict(os.environ,{'INDIA_RADAR_STATE_DIR':directory}),patch('radar.email_dispatch.checkpoint'):
                send=Mock(side_effect=OSError('ambiguous network response'))
                with self.assertRaisesRegex(RuntimeError,'held'):
                    main('test',send,'sender@gmail.com','recipient@example.org')
                with self.assertRaisesRegex(RuntimeError,'held'):
                    main('test',send,'sender@gmail.com','recipient@example.org')
                send.assert_called_once()
            state=State(Path(directory)/'radar.sqlite')
            self.assertEqual(state.db.execute('SELECT status FROM outbox WHERE event_id=?',(TEST_EVENT,)).fetchone()[0],'held')
            state.close()

    def test_checkpoint_failure_stops_before_gmail(self):
        from radar.email_dispatch import main
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory)/'.git').mkdir()
            state=State(Path(directory)/'radar.sqlite');state.close()
            send=Mock(return_value='gmail-message-id')
            with patch.dict(os.environ,{'INDIA_RADAR_STATE_DIR':directory}),patch('radar.email_dispatch.checkpoint',side_effect=RuntimeError('push denied')):
                with self.assertRaisesRegex(RuntimeError,'push denied'):
                    main('test',send,'sender@gmail.com','recipient@example.org')
            send.assert_not_called()

    def test_retry_only_when_provider_proves_no_send(self):
        class SafeError(Exception):
            retryable=True
            ambiguous=False
            code='oauth_network_error'
        with tempfile.TemporaryDirectory() as directory:
            state=State(Path(directory)/'radar.sqlite')
            source={'id':'marriott'}
            state.ingest(source,Snapshot([job()],1,1,True))
            fresh=job();fresh.external_id='124';fresh.namespace='verified:124'
            state.ingest(source,Snapshot([job(),fresh],2,1,True))
            send=Mock(side_effect=SafeError())
            self.assertEqual(dispatch(state,lambda:None,send,'sender@gmail.com','recipient@example.org')[0]['status'],'pending')
            self.assertEqual(state.db.execute('SELECT status FROM outbox').fetchone()[0],'pending')
            send.side_effect=None;send.return_value='gmail-message-id'
            self.assertEqual(dispatch(state,lambda:None,send,'sender@gmail.com','recipient@example.org')[0]['status'],'sent')
            self.assertEqual(dispatch(state,lambda:None,send,'sender@gmail.com','recipient@example.org'),[])
            state.close()

if __name__=='__main__':unittest.main()

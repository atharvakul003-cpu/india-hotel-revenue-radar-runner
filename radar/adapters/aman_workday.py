"""Aman official Workday catalogue scoped by its complete country facet."""
import json,math,re
from .common import clean
from ..models import Job,Snapshot,SourceError

class AmanWorkdayAdapter:
    version='aman_workday/1'
    endpoint='https://aman.wd103.myworkdayjobs.com/wday/cxs/aman/AmanGroupExternal/jobs'
    site='https://aman.wd103.myworkdayjobs.com/AmanGroupExternal'
    size=20

    def __init__(self,source,client):
        self.source,self.client=source,client
        if source.get('listing_url')!=self.site:
            raise SourceError('configuration','Aman official Workday board changed')

    def page(self,offset=0,country=None):
        body={'appliedFacets':{'locationCountry':[country]} if country else {},
              'limit':self.size,'offset':offset,'searchText':''}
        try:data=json.loads(self.client.request(self.endpoint,method='POST',body=body,headers={'Accept':'application/json','Referer':self.site}))
        except (ValueError,TypeError):raise SourceError('parse_error','Aman CXS response invalid') from None
        count=data.get('total') if isinstance(data,dict) else None
        rows=data.get('jobPostings') if isinstance(data,dict) else None
        if isinstance(count,bool) or not isinstance(count,int) or not 0<=count<=500 or not isinstance(rows,list) or len(rows)!=max(0,min(self.size,count-offset)):
            raise SourceError('incomplete','Aman CXS count or page length invalid')
        return data

    def india_facet(self,data):
        outer=next((f for f in data.get('facets',[]) if f.get('facetParameter')=='locationMainGroup'),None)
        countries=next((f for f in outer.get('values',[]) if f.get('facetParameter')=='locationCountry'),None) if outer else None
        values=countries.get('values') if countries else None
        if not isinstance(values,list) or sum(x.get('count',-1) for x in values)!=data['total']:
            raise SourceError('facet_mismatch','Aman country facet does not cover entire catalogue')
        india=[x for x in values if x.get('descriptor')=='India']
        if len(india)>1:raise SourceError('facet_mismatch','Aman India facet duplicated')
        if not india:return None,0
        value=india[0]
        if not isinstance(value.get('id'),str) or not isinstance(value.get('count'),int) or value['count']<1:
            raise SourceError('facet_mismatch','Aman India facet invalid')
        return value['id'],value['count']

    def parse(self,row):
        if not isinstance(row,dict):raise SourceError('malformed_job','Aman listing row invalid')
        title=clean(row.get('title',''));path=row.get('externalPath');location=clean(row.get('locationsText',''))
        match=re.search(r'_((?:JR)?\d+)$',path or '') if isinstance(path,str) else None
        if not title or not isinstance(path,str) or not path.startswith('/job/') or not match or not location:
            raise SourceError('malformed_job','Aman job identity, title or location missing')
        if 'india' not in location.lower():raise SourceError('country_scope','Aman India facet returned another country')
        return Job(match.group(1),title,self.site+path,self.source['source_id'],self.source['name'],
                   location=location,country_code='IN',namespace='aman:workday',
                   requisition_id=match.group(1),raw_identifiers={'externalPath':path})

    def fetch(self):
        initial=self.page();facet,total=self.india_facet(initial)
        if total==0:
            repeat=self.page();again,count=self.india_facet(repeat)
            if again or count or repeat['total']!=initial['total']:
                raise SourceError('listing_changed','Aman zero-India country facet changed')
            return Snapshot([],0,2,True)
        rows=[]
        for offset in range(0,total,self.size):
            data=self.page(offset,facet)
            if data['total']!=total:raise SourceError('listing_changed','Aman India filtered count changed')
            rows.extend(data['jobPostings'])
        jobs=[self.parse(row) for row in rows]
        if len({job.external_id for job in jobs})!=total:
            raise SourceError('duplicate_id','Aman Workday requisition repeated')
        repeat=self.page();again,count=self.india_facet(repeat)
        if again!=facet or count!=total:
            raise SourceError('listing_changed','Aman India facet changed during traversal')
        return Snapshot(jobs,total,math.ceil(total/self.size)+2,True)

    def enrich(self,job):
        path=job.raw_identifiers.get('externalPath')
        try:data=json.loads(self.client.get(self.endpoint[:-5]+path))
        except (ValueError,TypeError):raise SourceError('parse_error','Aman detail invalid JSON') from None
        info=data.get('jobPostingInfo') if isinstance(data,dict) else None
        if not isinstance(info,dict) or info.get('jobReqId')!=job.external_id or clean(info.get('title',''))!=job.title:
            raise SourceError('detail_mismatch','Aman detail identity changed')
        if info.get('country',{}).get('descriptor')!='India':
            raise SourceError('country_scope','Aman detail is outside India')
        job.description=clean(info.get('jobDescription',''))
        job.posted_raw=clean(info.get('postedOn',''))
        job.employment_type=clean(info.get('timeType',''))
        job.detail_status='feed_verified'
        return job

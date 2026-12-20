"""NILE's public jobs API linked by its official careers site."""
import json,math,re
from urllib.parse import quote
from .common import clean
from ..models import Job,Snapshot,SourceError
from ..rules import parse_posted

class NileAdapter:
    version='nile/1'
    base='https://baikalsphere.com/hr-api/public/careers/jobs'
    page_size=50

    def __init__(self,source,client):
        self.source,self.client=source,client
        if source.get('listing_url')!='https://careersatnile.com/careers/jobs' or 'baikalsphere.com' not in source.get('api_hosts',[]):
            raise SourceError('configuration','NILE official careers and API hosts must be explicitly approved')

    def page(self,n):
        try:payload=json.loads(self.client.get(f'{self.base}?page={n}&limit={self.page_size}'))
        except (ValueError,TypeError):raise SourceError('parse_error','NILE API returned invalid JSON') from None
        if not isinstance(payload,dict) or payload.get('success') is not True or not isinstance(payload.get('data'),dict):
            raise SourceError('parse_error','NILE API response envelope changed')
        data=payload['data'];rows=data.get('jobs');total=data.get('total')
        if not isinstance(rows,list) or isinstance(total,bool) or not isinstance(total,int) or not 0<=total<=500 or data.get('page')!=n or data.get('limit')!=self.page_size:
            raise SourceError('pagination','NILE public jobs count or pagination changed')
        if len(rows)!=max(0,min(self.page_size,total-(n-1)*self.page_size)):
            raise SourceError('incomplete','NILE jobs page length differs from advertised count')
        return rows,total

    def parse(self,row):
        if not isinstance(row,dict):raise SourceError('malformed_job','NILE job is not an object')
        slug=row.get('slug');title=clean(row.get('title',''))
        if not isinstance(slug,str) or not re.fullmatch(r'[a-z0-9-]{5,120}',slug) or not title:
            raise SourceError('malformed_job','NILE vacancy ID or title missing')
        raw=row.get('posted_at') or '';posted,precision=parse_posted(raw)
        if raw and not posted:raise SourceError('date_schema','NILE posting date invalid')
        city=clean(row.get('location_city') or '')
        return Job(slug,title,'https://careersatnile.com/careers/jobs/'+quote(slug),
                   self.source['source_id'],self.source['name'],hotel=clean(row.get('property') or ''),
                   location=(city+', India') if city else 'India',country_code='IN',
                   posted_at=posted,posted_precision=precision,posted_raw=raw,
                   employment_type=clean(row.get('employment_type') or ''),
                   summary=clean(' '.join([row.get('division') or '',row.get('department') or '',row.get('sub_department') or ''])),
                   namespace='nile:careersatnile.com',raw_identifiers={'slug':slug})

    def fetch(self):
        first,total=self.page(1);rows=list(first)
        for n in range(2,math.ceil(total/self.page_size)+1):
            chunk,again_total=self.page(n)
            if again_total!=total:raise SourceError('listing_changed','NILE total changed during pagination')
            rows+=chunk
        jobs=[self.parse(row) for row in rows]
        if len({j.external_id for j in jobs})!=total:raise SourceError('duplicate_id','NILE vacancy IDs repeated or missing')
        repeat,repeat_total=self.page(1)
        if repeat_total!=total or [(j.external_id,j.title) for j in map(self.parse,repeat)]!=[(j.external_id,j.title) for j in jobs[:len(first)]]:
            raise SourceError('listing_changed','NILE first page changed during check')
        return Snapshot(jobs,total,math.ceil(total/self.page_size)+1,True)

    def enrich(self,job):
        try:payload=json.loads(self.client.get(self.base+'/'+quote(job.external_id)))
        except (ValueError,TypeError):raise SourceError('parse_error','NILE job detail JSON invalid') from None
        data=payload.get('data') if isinstance(payload,dict) and payload.get('success') is True else None
        if not isinstance(data,dict) or data.get('slug')!=job.external_id or clean(data.get('title',''))!=job.title:
            raise SourceError('detail_mismatch','NILE detail identity differs from listing')
        job.description=clean(' '.join(str(data.get(k) or '') for k in ('jd_summary','jd_duties','jd_skills')))
        job.detail_status='feed_verified'
        return job

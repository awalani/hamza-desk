"""Public fuel inventory adapters. Tank ownership never establishes land ownership."""
import csv
import io
import json
import re
import threading
from collections import defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import openpyxl
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_sessions=threading.local()
def session():
    if not hasattr(_sessions,'client'):
        client=requests.Session();client.headers['User-Agent']='StationProspects/1.0 public-record-refresh'
        client.mount('https://',HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,502,503,504])))
        _sessions.client=client
    return _sessions.client

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.inputs={}; self.options=[];self.named=[];self.anchor=None;self.anchor_text=''
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='a' and a.get('href'): self.links.append(a['href'])
        if tag=='a':self.anchor=a.get('href');self.anchor_text=''
        if tag=='input' and a.get('name'): self.inputs[a['name']]=a.get('value','')
        if tag=='option': self.options.append(a.get('value',''))
    def handle_data(self,data):
        if self.anchor:self.anchor_text+=data
    def handle_endtag(self,tag):
        if tag=='a' and self.anchor:self.named.append((self.anchor,' '.join(self.anchor_text.split())));self.anchor=None

class FacilityTable(HTMLParser):
    def __init__(self):super().__init__();self.rows=[];self.row={};self.field=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='tr':self.row={}
        if tag=='td' and a.get('headers'):self.field=a['headers'];self.row[self.field]=''
        if tag.lower()=='br' and self.field:self.row[self.field]+='\n'
    def handle_data(self,data):
        if self.field:self.row[self.field]+=data
    def handle_endtag(self,tag):
        if tag=='td':self.field=None
        if tag=='tr' and 'Facility ID' in self.row:self.rows.append(self.row);self.row={}

def get(url, **kwargs):
    r=session().get(url, timeout=120, **kwargs); r.raise_for_status(); return r

def workbook(path):
    book=openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows=iter(book.active.values)
        header=[str(v or '').strip() for v in next(rows)]
        for row in rows:
            yield dict(zip(header,row))
    finally: book.close()

def text(value):
    if value is None: return ''
    if isinstance(value,float) and value.is_integer(): return str(int(value))
    return str(value).strip()

def number(value):
    try: return int(float(value or 0))
    except (ValueError,TypeError): return 0

def record(code, fid, name, address, city, county, zip='', owner='', owner_id='', operator='', phone='', retail=None, status='Registered in-use tank', source_date='Not supplied'):
    return dict(state=code,facility_id=text(fid),station=text(name),address=text(address),city=text(city).title(),county=re.sub(r' (County|Parish)$','',text(county),flags=re.I).title(),zip=text(zip)[:5],tank_owner=text(owner),tank_owner_id=text(owner_id),operator=text(operator),phone=text(phone),retail_fuel=retail,facility_status=status,source_date=source_date)

def install_date(value):
    if isinstance(value,datetime):return value.date().isoformat()
    value=text(value)
    for fmt in ['%m/%d/%Y','%Y-%m-%d','%Y-%m-%d %H:%M:%S']:
        try:return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:pass
    return ''

def tank_evidence(row,tank_id,value,status):
    day=install_date(value)
    row['ust_install_dates']=day
    row['ust_tank_details']='Tank '+text(tank_id)+': '+(day or 'installation date not supplied')+' · '+text(status)
    return row

def download(url, path, **kwargs):
    r=get(url,**kwargs); path.write_bytes(r.content); return r

def arcgis(url, fields='*', where='1=1'):
    """Fetch the complete ID set, then verify every chunk; never trust a first page."""
    def query(params):
        d=get(url+'/query',params=dict(f='json',**params)).json()
        if 'error' in d: raise ValueError('GIS query rejected: '+str(d['error'].get('message')))
        return d
    ids=query(dict(where=where,returnIdsOnly='true'))
    keys=ids.get('objectIds')
    if keys is None or ids.get('exceededTransferLimit') or len(keys)!=len(set(keys)): raise ValueError('GIS did not return a complete unique ID list')
    oid=ids.get('objectIdFieldName')
    for start in range(0,len(keys),100):
        batch=keys[start:start+100]
        d=query(dict(objectIds=','.join(map(str,batch)),outFields=fields,returnGeometry='false'))
        rows=[f['attributes'] for f in d.get('features',[])]
        if d.get('exceededTransferLimit') or len(rows)!=len(batch) or {r.get(oid) for r in rows}!=set(batch):
            raise ValueError('GIS result truncated or changed; previous data retained')
        yield from rows

def texas(cache):
    paths={}
    for suffix in ['fac','own','opr','ust']:
        path=cache/('TX-'+suffix+'.txt'); download(f'https://www.tceq.texas.gov/assets/public/admin/data/docs/pst_{suffix}.txt',path); paths[suffix]=path
    cut=lambda s,a,b:s[a-1:b].strip()
    owners=defaultdict(set); operators=defaultdict(set);phones=defaultdict(set)
    people=defaultdict(list);tanks=defaultdict(list)
    with paths['ust'].open(errors='replace') as f:
        for line in f:
            if len(line.rstrip('\r\n'))<102:raise ValueError('TCEQ tank layout changed')
            tanks[cut(line,17,22)].append(tank_evidence({},cut(line,23,32),cut(line,35,44),cut(line,63,92)))
    for role,target in [('own',owners),('opr',operators)]:
        with paths[role].open(errors='replace') as f:
            for line in f:
                if len(line.rstrip('\r\n')) < (681 if role=='own' else 666): raise ValueError('TCEQ relationship layout changed')
                fid=cut(line,31,36);target[fid].add((cut(line,37,47),cut(line,48,147)))
                if role=='opr' and cut(line,582,591): phones[fid].add(cut(line,582,591))
                start=215 if role=='own' else 200
                name=' '.join(v for v in [cut(line,start,start+14),cut(line,start+15,start+29),cut(line,start+30,start+57)] if v)
                if name:
                    tel=cut(line,597,606) if role=='own' else cut(line,582,591)
                    people[fid].append(dict(name=name,company=cut(line,48,147),role='Regulatory contact',title=cut(line,273,332) if role=='own' else cut(line,258,317),confidence='Contact listed; company ownership unconfirmed',source='https://www.tceq.texas.gov/assets/public/admin/data/docs/pst_'+role+'.txt',phone=tel,phone_type='Unknown',phone_source='https://www.tceq.texas.gov/assets/public/admin/data/docs/pst_'+role+'.txt'))
    with paths['fac'].open(errors='replace') as f:
        for line in f:
            if len(line.rstrip('\r\n'))<1318: raise ValueError('TCEQ facility layout changed')
            if cut(line,130,159)!='ACTIVE' or number(cut(line,163,166))<1: continue
            fid=cut(line,24,29)
            own=sorted(owners[fid]);op=sorted(operators[fid])
            row=record('TX',fid,cut(line,30,89),cut(line,171,220),cut(line,221,250),cut(line,553,587),cut(line,253,257),'; '.join(x[1] for x in own),own[0][0] if len(own)==1 else '', '; '.join(x[1] for x in op),'; '.join(sorted(phones[fid])),retail=cut(line,90,119)=='RETAIL')
            row['operator_id']=op[0][0] if len(op)==1 else ''
            row['people']=people[fid]
            row['facility_status']=cut(line,130,159)
            row['ust_install_dates']='; '.join(sorted({t['ust_install_dates'] for t in tanks[fid] if t['ust_install_dates']}))
            row['ust_tank_details']='; '.join(t['ust_tank_details'] for t in tanks[fid])
            row['ust_source']='https://www.tceq.texas.gov/assets/public/admin/data/docs/pst_ust.txt'
            yield row

def georgia(cache):
    page_url='https://epd.georgia.gov/ust-data-and-reporting';page=get(page_url).text;parser=Links();parser.feed(page)
    contact_urls={urljoin(page_url,url) for url,label in parser.named if 'Facility Contact Information' in label}
    if len(contact_urls)!=1:raise ValueError('Georgia contact download not uniquely found')
    contact_url=next(iter(contact_urls));contact_path=cache/'GA-contacts.xlsx';download(contact_url,contact_path)
    contact_rows=list(workbook(contact_path));contacts=defaultdict(list)
    for c in contact_rows:
        if 'LOCATION IDENTIFIER' not in c:raise ValueError('Georgia contact schema changed')
        if c['FACILITY STATUS']=='Active' and c['LOCATION STATUS']=='Active' and not c['end_date']:contacts[text(c['LOCATION IDENTIFIER'])].append(c)
    page_text=' '.join(re.sub('<[^>]+>',' ',page).split())
    revision=re.search(r'Revised ([A-Za-z]+ \d{4})',page_text)
    contact_revision=re.search(r'Revised ([A-Za-z]+ \d{4})',page_text.split('Facility Contact Information',1)[-1])
    path=cache/'GA-facilities.xlsx'; download('https://epd.georgia.gov/document/document/ust-data-all-counties-2/download',path)
    for r in workbook(path):
        if 'Tank Status' not in r: raise ValueError('Georgia workbook schema changed')
        if r['Tank Status']!='Currently in Use': continue
        if re.sub(r'[^A-Z]','',text(r['County']).upper())=='OUTOFSTATE':continue
        row=record('GA',r['Facility ID'],r['Facility Name'],r['Facility Street Address'],r['Facility City'],r['County'],source_date=revision[1] if revision else 'Not supplied')
        listed=contacts[text(r['Facility ID'])]
        row['regulatory_contact']='; '.join(sorted({(text(c['FIRST NAME'])+' '+text(c['LAST NAME'])).strip() for c in listed if text(c['FIRST NAME']) or text(c['LAST NAME'])}))
        row['regulatory_organization']='; '.join(sorted({text(c['COMPANY NAME']) for c in listed if c['COMPANY NAME']}))
        row['contact_source']=contact_url;row['contact_source_date']=contact_revision[1] if contact_revision else 'Not supplied'
        row['regulatory_role']='Source role code RO; owner/operator relationship unverified'
        tank_evidence(row,r.get('UST Legacy Tank No.'),r.get('Tank Installation Date'),r['Tank Status'])
        yield row

def alabama(cache):
    page='https://adem.alabama.gov/waste/ust-compliance';parser=Links();parser.feed(get(page).text)
    links=[urljoin(page,v) for v in parser.links if re.search(r'/USTFacilities\.xlsx(?:\?|$)',v,re.I)]
    if len(set(links))!=1: raise ValueError('Alabama monthly facility download not uniquely found')
    path=cache/'AL-facilities.xlsx';download(links[0],path)
    permit_links=[urljoin(page,v) for v in parser.links if re.search(r'/FacilityIDsPermitNumbers\.xlsx(?:\?|$)',v,re.I)]
    if len(set(permit_links))!=1:raise ValueError('Alabama permit cross-reference not uniquely found')
    permit_path=cache/'AL-permits.xlsx';download(permit_links[0],permit_path)
    current=defaultdict(list)
    for p in workbook(permit_path):
        if 'Summary - UST - Number of Currently in Use Tanks' not in p:raise ValueError('Alabama tank summary schema changed')
        # Facility Number S<site>-<county> corresponds to the two trailing
        # components of Permit Number <permittee>-<county>-<zero-padded site>.
        # Legacy System Id is a different key and must never be used here.
        match=re.fullmatch(r'\d+-(\d+)-(\d+)',text(p['Permit Number']))
        if match and p['Status']=='In Effect' and not p['Termination Date'] and number(p['Summary - UST - Number of Currently in Use Tanks'])>0:current[f'S{int(match[2])}-{int(match[1])}'].append(p)
    matched=set()
    for r in workbook(path):
        if 'Site Types' not in r or 'Number' not in r: raise ValueError('Alabama workbook schema changed')
        fid=text(r['Number'])
        if r['Status']!='Active' or fid not in current:continue
        matched.add(fid);permits=current[fid]
        row=record('AL',r['Number'],r['Name'],r['Address Street'],r['Address City'],r['County'],r['Address PostalCode'],phone='; '.join(sorted({text(p['Permittee Phone']) for p in permits if p['Permittee Phone']})),retail='Gasoline Dispensing Facility' in text(r['Site Types']))
        row['registered_permittee']='; '.join(sorted({text(p['Permittee']) for p in permits if p['Permittee']}))
        yield row
    if len(matched)<len(current)*0.95:raise ValueError('Alabama facility/permit cross-reference incomplete')

def mississippi(cache):
    path=cache/'MS-facilities.csv';download('https://opcgis.deq.state.ms.us/muster/MUSTERWeb/muster_export/USTinfo.csv',path)
    with path.open(encoding='utf-8-sig',errors='replace',newline='') as f:
        reader=csv.DictReader(f)
        if not {'FACILITY_ID','TankStatus','OWNER_ID','o_name'}.issubset(reader.fieldnames or []): raise ValueError('Mississippi CSV schema changed')
        for r in reader:
            if r['TankStatus']!='Currently In Use': continue
            yield tank_evidence(record('MS',r['FACILITY_ID'],r['FacName'],r['LocAddr'],r['LocCity'],r['County'],r['LocZip'],r['o_name'],r['OWNER_ID'],phone=r['OwnPhone']),r.get('TANK_INDEX'),r.get('DATEINSTALLEDTANK'),r['TankStatus'])

def new_mexico(cache):
    url='https://mercator.env.nm.gov/server/rest/services/pstb/petroleum_storage_tank_facilities/FeatureServer/1'
    for r in arcgis(url):
        if number(r['UST_CURR_IN_USE'])<1: continue
        yield record('NM',r['FACILITY_ID'],r['FACILITY_NAME'],r['ADDRESS1'],r['CITY'],r['COUNTY'],r['ZIP'],r['OWNER_NAME'],r['OWNER_ID'])

def arizona(cache):
    url='https://services.arcgis.com/SzoH1oFM2apCSkx3/arcgis/rest/services/UST/FeatureServer/0'
    for r in arcgis(url,where="STATUS='Open'"):
        if r['STATUS']!='Open': continue
        generated=r.get('GENERATED')
        day=datetime.fromtimestamp(generated/1000,timezone.utc).date().isoformat() if generated else 'Not supplied'
        kind=text(r.get('PLACE_TYPE'))
        yield record('AZ',r['FACILITY'],r['PLACE_NAME'],r['ADDRESS'],r['CITY'],r['COUNTY'],r['ZIP_CODE'],r['CURR_TANK_OWNER'],operator=r['CURR_TANK_OPER'],retail=kind=='GAS FILLING STATION - COMMERCIAL' if kind else None,source_date=day)

def oklahoma(cache):
    url='https://gis.occ.ok.gov/server/rest/services/Hosted/Facilities/FeatureServer/0'
    for r in arcgis(url,where='active_ust_tank_count > 0 OR active_ast_tank_count > 0'):
        if number(r['active_ust_tank_count'])+number(r['active_ast_tank_count'])<1: continue
        yield record('OK',r['facility_number'],r['facility_name'],r['address1'],r['city'],r['county'],r['zip_code'],r['owner_name'],r['owner_id'],phone=r['phone'],retail=r['facility_type']=='Gas Station')

def louisiana(cache):
    url='https://internet.deq.louisiana.gov/portal/DIVISIONS/UNDER-GROUND-STORAGE-TANK/CURRENT-UST-TANK-CERTIFICATES'
    s=requests.Session(); r=s.get(url,timeout=120);r.raise_for_status();parser=Links();parser.feed(r.text)
    data={k:v for k,v in parser.inputs.items() if k.startswith('__')}
    data.update(__EVENTTARGET='dnn$ctr520$dnn',__EVENTARGUMENT='CSV,Export,,M')
    response=s.post(url,data=data,timeout=120);response.raise_for_status()
    reader=csv.DictReader(io.StringIO(response.text))
    if not {'AI_NUMBER','OWNER_NAME','FISCAL_YEAR'}.issubset(reader.fieldnames or []): raise ValueError('Louisiana export schema changed')
    rows=list(reader)
    total=re.search(r"ows\.Create\('520',[^\r\n]*?'/portal/DesktopModules/OWS/',\s*(\d+),-1",r.text)
    if not total or len(rows)!=int(total[1]): raise ValueError('Louisiana export incomplete: row count differs from the source page')
    # Preserve certificate year as evidence; it does not establish physical operation today.
    now=datetime.now(timezone.utc); fiscal=now.year+(now.month>=7)
    for r in rows:
        if number(r['FISCAL_YEAR'])<fiscal: continue
        yield record('LA',r['AI_NUMBER'],r['AI_NAME'],r['PHYSICAL_ADDRESS'],r['CITY'],r['PARISH'],r['ZIP_CODE'],r['OWNER_NAME'],status='Certificate listed for fiscal year '+r['FISCAL_YEAR']+'; operation unconfirmed',source_date=r['DATE_ISSUED'])

def arkansas(cache):
    url='https://adeq.state.ar.us/rst/programs/fees/facility_data.aspx'
    response=session().post(url,data={'Search':'Search','C_Active_UST':'X','RecordsPerPage':'10000','PageNo':'1'},timeout=120);response.raise_for_status()
    parser=FacilityTable();parser.feed(response.text)
    count=re.search(r'Recs Found</abbr>:\s*&nbsp;([\d,]+)',response.text)
    if not count or len(parser.rows)!=int(count[1].replace(',','')):raise ValueError('Arkansas search did not return the full reported facility count')
    for r in parser.rows:
        if r['In-use Tanks'].strip()!='X' or r['Underground'].strip()!='X':continue
        location=[' '.join(s.split()) for s in r['Location Name/Address'].split('\n') if s.strip()]
        if len(location)<4:raise ValueError('Arkansas address layout changed')
        match=re.fullmatch(r'(.+),\s*AR\s*(\d{5})(?:-\d{4})?',location[-2])
        if not match:raise ValueError('Arkansas city/ZIP layout changed')
        row=record('AR',''.join(r['Facility ID'].split()),location[0],', '.join(location[1:-2]),match[1],location[-1].removeprefix('County:'),match[2],' '.join(r['Owner Name'].split()),''.join(r['Owner ID'].split()))
        yield row

def tennessee(cache):
    """Import current Tennessee facilities and resolve their counties in one public Census batch."""
    import csv
    import io

    path=cache/'TN-facilities.xlsx'
    download('https://www.tn.gov/content/dam/tn/environment/ust/doc/data/ust_all-tn-facilities.xlsx',path,headers={'Referer':'https://www.tn.gov/environment/ust/data-reports.html'})
    source_date='Monthly report; exact date not supplied in workbook'
    try:
        source_page=get('https://www.tn.gov/environment/ust/data-reports.html').text
        date_match=re.search(r'accurate as of\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})',re.sub(r'<[^>]+>',' ',source_page),re.I)
        if date_match:source_date=date_match[1]
    except requests.RequestException:
        pass
    raw=[]
    required={'FACILITY_ID_UST','FACILITY_NAME','FACILITY_ADDRESS1','FACILITY_CITY','FACILITY_ZIP','FACILITY_TYPE','FACILITY_STATUS','CIU_CNT','GIA_OWNER_ID','OWNER_NAME'}
    for r in workbook(path):
        if not required.issubset(r):raise ValueError('Tennessee facility workbook schema changed')
        if r['FACILITY_STATUS']!='Active' or number(r['CIU_CNT'])<1:continue
        address=' '.join(v for v in [text(r['FACILITY_ADDRESS1']),text(r.get('FACILITY_ADDRESS2'))] if v)
        if not address or not text(r['FACILITY_CITY']):continue
        kind=text(r['FACILITY_TYPE'])
        row=record('TN',r['FACILITY_ID_UST'],r['FACILITY_NAME'],address,r['FACILITY_CITY'],'',r['FACILITY_ZIP'],r['OWNER_NAME'],r['GIA_OWNER_ID'],retail=True if kind=='Gas Station or Truck Stop' else None if kind=='Other or Unknown' else False,status='Active facility with at least one currently in-use tank',source_date=source_date)
        row['tank_owner_id']=text(r['GIA_OWNER_ID'])
        row['tank_owner_type']=text(r['OWNER_TYPE'])
        raw.append(row)
    if len(raw)<100:raise ValueError('Tennessee active in-use facility inventory was unexpectedly small')

    # Census batch geocoding returns county FIPS. TN county FIPS codes are odd
    # numbers in alphabetical county order; use the already-bundled official
    # county names and only populate a county for returned Match records.
    names=json.loads((Path(__file__).resolve().parents[1]/'data/areas.json').read_text(encoding='utf8'))['states']['TN']['counties']
    fips={f'{1+2*i:03d}':name for i,name in enumerate(names)}
    source='https://geocoding.geo.census.gov/geocoder/geographies/addressbatch'
    output=io.StringIO(newline='');writer=csv.writer(output,lineterminator='\n')
    for row in raw:writer.writerow([row['facility_id'],row['address'],row['city'],'TN',row['zip']])
    response=session().post(source,data={'benchmark':'Public_AR_Current','vintage':'Current_Current'},files={'addressFile':('tn-facilities.csv',output.getvalue().encode('utf8'),'text/csv')},timeout=180)
    response.raise_for_status()
    reader=csv.reader(io.StringIO(response.content.decode('utf-8-sig')))
    results={}
    for fields in reader:
        if len(fields)<4:continue
        fid,_,status,accuracy=fields[:4]
        if status!='Match':continue
        if len(fields)<10:raise ValueError('Census matched-address response schema changed')
        if fields[8]=='47':results[fid]=(fips.get(fields[9],''),accuracy)
    if len(results)<len(raw)*0.75:raise ValueError('Census geocoder matched fewer than 75% of Tennessee locations; prior data retained')
    for row in raw:
        county,accuracy=results.get(row['facility_id'],('',''))
        row['county']=county
        row['county_source']=source
        row['county_geocode_match']='Census '+accuracy if county else 'No county match'
        yield row

ADAPTERS={'TX':texas,'TN':tennessee,'GA':georgia,'AL':alabama,'MS':mississippi,'NM':new_mexico,'AZ':arizona,'OK':oklahoma,'LA':louisiana,'AR':arkansas}

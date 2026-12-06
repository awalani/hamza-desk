"""Download complete public map extracts without touching the app's source snapshots.

Research-only dependency: pip install osmium requests
"""
import argparse
import json
from pathlib import Path
import requests


def main():
    import osmium
    parser=argparse.ArgumentParser();parser.add_argument('--cache',required=True,type=Path);args=parser.parse_args()
    args.cache.mkdir(parents=True,exist_ok=True)
    for state,slug in [('TX','texas'),('GA','georgia'),('MS','mississippi')]:
        target=args.cache/(state+'.osm.pbf')
        url='https://download.geofabrik.de/north-america/us/'+slug+'-latest.osm.pbf'
        # Reuse this run's extract; choose a new cache directory for fresh research.
        if not target.exists():
            partial=target.with_suffix('.partial');size=0
            with requests.get(url,stream=True,timeout=(20,90)) as response:
                response.raise_for_status();expected=int(response.headers.get('Content-Length','0'))
                with partial.open('wb') as output:
                    for chunk in response.iter_content(1024*1024):
                        size+=len(chunk)
                        if size>3_000_000_000:raise ValueError('Extract exceeds size limit')
                        output.write(chunk)
            if expected and expected!=size:raise ValueError('Incomplete download')
            partial.replace(target)
        elements=[]
        for obj in osmium.FileProcessor(str(target)).with_filter(osmium.filter.TagFilter(('amenity','fuel'))):
            elements.append(dict(type='node' if obj.is_node() else 'way' if obj.is_way() else 'relation',id=obj.id,tags=dict(obj.tags)))
        if len(elements)<100:raise ValueError('Unexpectedly small fuel extract')
        reader=osmium.io.Reader(str(target));stamp=reader.header().get('osmosis_replication_timestamp');reader.close()
        result=dict(elements=elements,extract_source=url,source_date=stamp)
        out=args.cache/(state+'-osm.json');temp=out.with_suffix('.tmp')
        temp.write_text(json.dumps(result),encoding='utf8');temp.replace(out)
        print(state,len(elements),'public fuel listings',flush=True)


if __name__=='__main__':main()

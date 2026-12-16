"""Inspect a saved purchased component's source; preserve bounded, source-linked dimension evidence."""
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import zlib

import cad_history as cad
import projects
import public_document


def directory(pid, purchase, source):
    def path(key):
        identity=[key,purchase.get('manufacturer'),purchase.get('mpn'),purchase.get(source)]
        return projects.ROOT/'supplier-document-checks'/pid/hashlib.sha256(cad.encode(identity)).hexdigest()
    if source in ('drawing','catalog') and purchase.get('drawing')==purchase.get('catalog'):
        drawing=path('drawing');catalog=path('catalog')
        return catalog if (catalog/'source.json').exists() and not (drawing/'source.json').exists() else drawing
    return path(source)


def read_json(path):
    return json.loads(path.read_bytes()) if path.is_file() else {}


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        out.write(data)
    Path(out.name).replace(path)


def model_features(db,doc,key):
    part=doc['parts'][key];resolved=cad.resolve(doc['parts'],[key])[key]
    if resolved['features']:
        return resolved['features'],[f['id'] for f in part['features'][:part.get('tip',0)]]
    # Imported solids can still be checked in their saved component coordinate frame.
    row=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(part.get('mesh'),)).fetchone()
    if not row:return [],[]
    vertices=json.loads(zlib.decompress(row[0])).get('v',[])
    if not vertices:return [],[]
    frame=resolved['frame']
    spans=[]
    for axis in range(3):
        values=[sum(frame[j][axis]*(v[j]-frame[j][3]) for j in range(3)) for v in vertices]
        spans.append(round(max(values)-min(values),6))
    return [dict(type='mesh bounds',args=dict(zip(('width','depth','height'),spans)))],['@bounds']


def model_lengths(features):
    return {(i,parameter):value for i,feature in enumerate(features) for parameter,value in feature['args'].items()
            if parameter in ('width','depth','height','diameter','size') or parameter in ('x','y') and value!=0}


def remaining(features,rows):
    witnessed={(row['featureIndex'],row['parameter']):row['modelMm'] for row in rows}
    return [(i,param) for (i,param),value in model_lengths(features).items() if witnessed.get((i,param))!=value]


def model_review_path(folder,source,features):
    # The same catalog part can be modeled as a keep-out envelope, an exact solid, or several instances.
    shape=hashlib.sha256(cad.encode(features)).hexdigest()
    return folder/('dimensions-'+source['sha256']+'-'+shape+'.json')


def for_model(folder,source,features):
    if not source.get('sha256') or source.get('status') not in ('needs review','inspected'):
        return source
    return dict(source,**read_json(model_review_path(folder,source,features)))


def source_requirement(pid,purchase,resolved,source='drawing'):
    if not purchase.get(source):
        return None
    folder=directory(pid,purchase,source)
    record=read_json(folder/'source.json')
    if record.get('status') in ('needs review','inspected'):
        record=for_model(folder,record,resolved())
        if record.get('status')=='reviewed':return None
    if not record and purchase.get('geometry')=='measured sample':return None
    return record.get('reason') or f'The {source} link has not been inspected. Record the source dimensions used to model this catalog part.'


def purchase_requirements(pid,purchase,resolved):
    """A dimensioned catalog page is a source. Each attached drawing or CAD file must also stand on its own."""
    attached=[key for key in ('drawing','cad') if purchase.get(key)]
    if not attached and purchase.get('geometry')!='measured sample':
        attached=['catalog']
    for source in attached:
        issue=source_requirement(pid,purchase,resolved,source)
        if issue:
            yield source,issue


def public_result(result):
    return {k:v for k,v in result.items() if k not in ('contentType',)}


def content(metadata,image=None):
    blocks=[dict(type='text',text=json.dumps(metadata,ensure_ascii=False))]
    if image and image.is_file():
        blocks.append(dict(type='image',mimeType='image/jpeg',data=base64.b64encode(image.read_bytes()).decode()))
    return dict(content=blocks,summary=metadata.get('reason',metadata.get('status','Inspect source')))


def inspect(db,pid,request):
    if type(request.get('revision')) is not int or request['revision']<1:raise ValueError('Choose a saved CAD revision.')
    rid,doc=cad.rev(db,pid,request['revision']);key=cad.identifier(request['component'])
    part=doc['parts'].get(key)
    if not part:raise ValueError('Select a component in this saved revision.')
    purchase=(part.get('manufacturing') or {}).get('purchase') or {}
    source=request.get('source','drawing')
    if source not in ('catalog','drawing','cad') or not purchase.get(source):
        raise ValueError('Select the saved purchase.catalog, purchase.drawing or purchase.cad URL for this part.')
    url=purchase[source];folder=directory(pid,purchase,source);folder.mkdir(parents=True,exist_ok=True)
    page=request.get('page',1)
    if type(page)is not int or page<1:raise ValueError('Select a positive page number.')
    mode=request.get('mode','inspect')
    if mode not in ('inspect','record'):raise ValueError('Use inspect or record.')
    path=folder/'source.json'
    with projects.guide_lock(path):
        record=read_json(path)
        if mode=='record':
            return confirm(db,rid,key,doc,request,folder,record,page)
        # HTML catalogs are read on demand. Only the bounded excerpt used in the review is saved.
        refresh=request.get('refresh',False)
        if type(refresh)is not bool:raise ValueError('refresh must be true or false.')
        cached_page=folder/f"page-{record.get('sha256','')}-{page}.json"
        def result_with_model(extracted):
            features,ids=model_features(db,doc,key)
            modeled=for_model(folder,record,features)
            left=remaining(features,modeled.get('dimensions',[]))
            return dict(**public_result(modeled),page=page,**extracted,remainingCount=len(left),
                        remaining=[dict(feature=ids[i],parameter=p,modelMm=features[i]['args'][p]) for i,p in left[:80]])
        if not refresh and record.get('sha256') and cached_page.is_file():
            extracted=read_json(cached_page);preview=cached_page.with_suffix('.jpg')
            return content(result_with_model(extracted),preview)
        binary=folder/(record.get('sha256','no-document')+'.bin')
        if not refresh and binary.is_file() and record.get('sha256'):
            raw=binary.read_bytes();final_url=record['url'];mime=record['contentType']
        else:
            try:status,final_url,raw,mime=public_document.read(url)
            except (TimeoutError,OSError) as exc:
                status,final_url,raw,mime=0,url,b'',''
            if status!=200:
                status_name='unavailable' if status in (404,410) else 'access review'
                reason=(f'Saved document returned HTTP {status}.' if status else 'Public manufacturer host could not be reached.')
                result=dict(status=status_name,reason=reason,url=final_url)
                # A transient network outage cannot invalidate a previously witnessed immutable snapshot.
                if status in (404,410) or not record.get('sha256'):write(path,cad.encode(result))
                return content(result)
        digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            local=Path(temp)/'source';local.write_bytes(raw)
            preview=Path(temp)/'preview.jpg'
            run=subprocess.run([cad.cad_python(),str(Path(__file__).with_name('product_page.py')),str(local),mime,final_url,
                                purchase['mpn'],str(page),str(preview)],capture_output=True,timeout=60)
            if run.returncode:
                raise ValueError('Could not inspect this document page: '+run.stderr.decode(errors='replace').strip().split('\n')[-1][:160])
            extracted=json.loads(run.stdout)
            target=folder/f'page-{digest}-{page}.json'
            if extracted['format'] in ('PDF','image','STEP solid'):
                binary=folder/(digest+'.bin')
                if not binary.exists():write(binary,raw)
            if preview.is_file():write(target.with_suffix('.jpg'),preview.read_bytes())
            if digest!=record.get('sha256'):
                record=dict(status='needs review',reason='Inspect the document and record the model dimensions it supports.',
                            url=final_url,sha256=digest,contentType=mime)
            if source=='cad' and extracted['format']!='STEP solid':
                record.update(status='needs STEP',reason='This CAD link did not return one readable STEP solid file. Use a direct STEP or a ZIP with one STEP; put dimensional web pages in the catalog or drawing field.')
            elif extracted['format']=='unsupported':
                record.update(status='insufficient',reason='This source contains no supported drawing, image or catalog text.')
            elif record['status']!='insufficient' and extracted['format']=='image' and max(extracted['width'],extracted['height'])<128:
                record.update(status='thumbnail',reason=f"Small source image ({extracted['width']} × {extracted['height']} px). Inspect its content or use a full-size manufacturer drawing.")
            write(target,cad.encode(extracted));write(path,cad.encode(record))
            return content(result_with_model(extracted),preview)


def confirm(db,rid,key,doc,request,folder,source,page):
    if not source.get('sha256') or request.get('sha256')!=source['sha256']:
        raise ValueError('Inspect the exact supplier document and use its returned SHA-256.')
    stored=folder/f"page-{source['sha256']}-{page}.json"
    if not stored.is_file():raise ValueError('Inspect the cited page before recording the review.')
    evidence=read_json(stored)
    if request.get('classification')=='not dimensional':
        source.update(status='insufficient',reason=projects.clean(request.get('reason'),240,'what the actual source shows'))
        source.pop('dimensions',None)
    else:
        if request.get('source')=='cad' and evidence['format']!='STEP solid':
            raise ValueError('Inspect a valid supplier STEP for the CAD source.')
        if evidence['format']=='unsupported' or evidence['format']=='image' and max(evidence['width'],evidence['height'])<128:
            raise ValueError('A full-size dimensional drawing or the dimensioned manufacturer catalog page is required.')
        if request.get('classification','dimensioned')!='dimensioned':raise ValueError('Record a dimensioned page or classify the document as not dimensional.')
        dimensions=request.get('dimensions')
        if not isinstance(dimensions,list) or not 1<=len(dimensions)<=24:
            raise ValueError('Record the CAD feature, parameter and supplier value for each fit-critical dimension on this page.')
        features,ids=model_features(db,doc,key)
        review_path=model_review_path(folder,source,features)
        prior=read_json(review_path)
        witnessed=[]
        for item in dimensions:
            feature=item.get('feature');parameter=item.get('parameter')
            if feature not in ids or parameter not in ('width','depth','height','diameter','size','x','y'):
                raise ValueError('Choose an active CAD feature and a dimensional parameter.')
            i=ids.index(feature);model=features[i]['args'].get(parameter)
            value=cad.scalar(item.get('sourceMm'))
            if type(model) not in (int,float):raise ValueError('The selected CAD parameter is not a length.')
            row=dict(feature=feature,featureIndex=i,parameter=parameter,sourceMm=value,modelMm=model,page=page)
            quote=item.get('quote')
            if evidence['format']=='STEP solid':
                measure=item.get('sourceMeasure')
                verified=evidence['measurementsMm'].get(measure)
                if verified is None or not math.isclose(verified,value,abs_tol=1e-7):
                    raise ValueError('Select the returned STEP measurement name and its actual value.')
                row['sourceMeasure']=measure
            elif quote:
                quote=projects.clean(quote,320,'the exact printed supplier row')
                normalized=lambda v:' '.join(v.split()).casefold()
                if normalized(quote) not in normalized(evidence['text']):
                    raise ValueError('The cited text must appear on the inspected page.')
                unit=item.get('unit','mm');scales={'mm':1,'cm':10,'m':1000,'in':25.4}
                if unit not in scales:raise ValueError('Select the printed unit mm, cm, m or in.')
                values=re.findall(r'(?<![.\d])-?\d+(?:[.,]\d+)?(?:/\d+)?',quote.replace('−','-'))
                def printed(token):
                    n,_,d=token.replace(',','.').partition('/')
                    return float(n)/float(d or 1)*scales[unit] if d!='0' else math.inf
                if not any(math.isclose(printed(n),value,abs_tol=1e-7) for n in values):
                    raise ValueError('The cited row must contain the stated supplier value in the printed units.')
                row['unit']=unit
                row['quote']=quote
            else:
                region=item.get('region')
                if not evidence['visual'] or not isinstance(region,list) or len(region)!=4 or not all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in region) or not (region[0]<region[2] and region[1]<region[3]):
                    raise ValueError('For a scanned drawing, identify the dimension with a normalized [left,top,right,bottom] rectangle and its printed label.')
                row.update(region=region,label=projects.clean(item.get('label'),160,'the printed dimension label'))
            if not math.isclose(value,model,abs_tol=1e-7):
                row['allowance']=projects.clean(item.get('allowance'),240,'how the model represents the supplier dimension')
            witnessed.append(row)
        regions=[row['region'] for row in witnessed if 'region' in row]
        if regions:
            run=subprocess.run([cad.cad_python(),str(Path(__file__).with_name('product_page.py')),'--regions',
                                str(stored.with_suffix('.jpg')),json.dumps(regions)],capture_output=True,timeout=12)
            if run.returncode or not all(json.loads(run.stdout)):
                raise ValueError('Each drawing crop must contain legible printed marks from the cited page.')
        retained={(row['featureIndex'],row['parameter']):row for row in prior.get('dimensions',[])}
        retained.update({(row['featureIndex'],row['parameter']):row for row in witnessed})
        missing=remaining(features,list(retained.values()))
        n=len(missing)
        review=dict(status='partial' if missing else 'reviewed',dimensions=list(retained.values()),
                    reason=(f'{n} modeled '+('dimension needs' if n==1 else 'dimensions need')+' source evidence for this purchased part.' if missing
                            else 'Supplier dimensions reviewed against the saved CAD features.'))
        write(review_path,cad.encode(review))
        source.update(status='inspected',reason='The document is available. Review its dimensions against this CAD shape.')
        write(folder/'source.json',cad.encode(source))
        return content(dict(**public_result(dict(source,**review)),revision=rid,part=key))
    write(folder/'source.json',cad.encode(source))
    return content(dict(**public_result(source),revision=rid,part=key))

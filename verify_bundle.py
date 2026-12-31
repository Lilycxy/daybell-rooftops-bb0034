"""Package verification utility. Standard library, offline, read-only. Run from the extracted project."""
from pathlib import Path
import csv, hashlib,json,struct,wave,zlib,sys
ROOT=Path(__file__).resolve().parent
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as file:
  for b in iter(lambda:file.read(2**20),b''):h.update(b)
 return h.hexdigest()
def require(pass_,why):
 if not pass_:raise ValueError(why)
def collect(root):
 entries={}
 for line in (root/'SHA256SUMS.txt').read_text('utf8').splitlines():
  digest,name=line.split('  ',1)
  file=(root/name).resolve()
  require(root.resolve() in file.parents and not file.is_symlink() and file.is_file(),name)
  require(name not in entries and len(digest)==64,name)
  entries[name]=digest
 return entries
def image_header(file):
 with file.open('rb') as x:
  a=x.read(33)
  x.seek(-12,2);tail=x.read()
 require(a[:8]==bytes.fromhex('89504e470d0a1a0a') and a[12:16]==b'IHDR' and tail==bytes.fromhex('0000000049454e44ae426082'),file.name)
 require(zlib.crc32(a[12:29])==int.from_bytes(a[29:33],'big'),file.name)
 return struct.unpack('>IIBB',a[16:26])
def validate(root):
 entries=collect(root)
 manifest=json.loads((root/'manifest.json').read_text(encoding='utf8'))
 files=manifest['files']
 require(len(files)==len(entries)-1,'Manifest length')
 declared={}
 for row in files:
  name=row['path'];declared[name]=row['sha256']
  require(name in entries and entries[name]==row['sha256'] and (root/name).stat().st_size==row['bytes'],name)
 require(set(declared)==set(entries)-{'manifest.json'},'Inventory')
 for rel,expected in entries.items():require(sha(root/rel)==expected,'SHA-256 '+rel)
 print('PASS 1/4 | SHA-256',len(entries),'files')
 reads=json.loads((root/'08_preview'/'checks.json').read_text(encoding='utf8'))
 require(reads['sha256']==entries['01_project/Daybell.blend'],'Scene version')
 require(reads['markers']==[1,109,219,426] and reads['palm_contacts']==1936 and reads['plant_checks']==1730 and reads['bell_taps']==[533],'Saved checks')
 evidence=json.loads((root/'08_preview'/'clearance.json').read_text(encoding='utf8'))
 r=evidence['rows']
 require(evidence['model_sha256']==reads['sha256'] and [a[0] for a in r]==list(range(1,577)),'Curve and source')
 require([a[0] for a in r if a[-1] is not None]==list(range(266,303))+list(range(324,367)),'Overlap intervals')
 require(min((a[-1],a[0]) for a in r if a[-1] is not None)==(78.579,345),'Minimum clearance')
 html=(root/'08_preview'/'试审.html').read_text(encoding='utf8')
 require(json.dumps(r,separators=(',',':')) in html,'Offline graph')
 with (root/'shotlist.csv').open('r',encoding='utf-8-sig',newline='') as f:shots=list(csv.DictReader(f))
 require(len(shots)==4,'Number of cameras')
 next_frame=1;ids=set()
 for j,x in enumerate(shots,1):
  a,m,b=[int(x[k]) for k in ('frame_in','frame_mid','frame_out')]
  require(x['shot']==f'SH{j:02d}' and next_frame==a==reads['markers'][j-1] and m==(a+b)//2 and int(x['frames'])==b-a+1 and int(x['fps'])==24,'Boundaries')
  require(x['proxy'] in entries and x['comparison'] in entries and image_header(root/x['comparison'])[:2]==(2560,720),'Per-shot review assets')
  for f in range(a,b+1):
   name=x['frame_dir']+f'/frame_{f:04d}.png'
   require(name in entries and image_header(root/name)==(1280,720,16,2),name)
   ids.add(name)
  next_frame=b+1
 require(next_frame==577 and ids=={k for k in entries if k.startswith('04_render/')},'Frame sequence')
 require(image_header(root/'08_preview'/'Contact-12.png')[:2]==(1264,956),'Contact sheet')
 print('PASS 2/4 | 4 cameras, 576 RGB16 frames, 4 proxies and 4 side-by-side checks')
 sound=root/'06_audio'
 sources=json.loads((sound/'licenses.json').read_text(encoding='utf8'))
 require(len(sources)==9,'Source count')
 for s in sources:
  path='06_audio/foley/'+s['id']+'.wav'
  require(entries[path]==s['delivered_sha256'] and s['license']=='CC0 1.0','WAV container '+s['id'])
  with wave.open(str(root/path),'rb') as w:
   require((w.getframerate(),w.getnchannels(),w.getsampwidth())==(48000,1,2),'Foley format '+s['id'])
   payload=w.readframes(w.getnframes())
   require(len(payload)==w.getnframes()*2 and hashlib.sha256(payload).hexdigest()==s['pcm_sha256'],'PCM samples '+s['id'])
 events=json.loads((sound/'cues.json').read_text(encoding='utf8'))
 require(len(events['cues'])==81 and all(e['source'] in {s['id'] for s in sources} for e in events['cues']),'Event list')
 for path in ('Air','Steps','Timber','Bell','Mix'):
  with wave.open(str(sound/(path+'.wav')),'rb') as w:
   require((w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())==(48000,2,2,1152000),path)
 print('PASS 3/4 | 9 Foley sources, 81 cues, 4 isolated tracks and 24 s stereo mix')
 media=json.loads((root/'08_preview'/'media-checks.json').read_text(encoding='utf8'))
 require(len(media['exports'])==6,'Export count')
 for item in media['exports']:
  require(item['sha256']==entries[item['path']] and item['frames']==item['end']-item['start']+1 and item['fps']==24,item['path'])
 require(media['exports'][0]['frames']==576 and media['exports'][1]['frames']==207,'Master and trial')
 print('PASS 4/4 | The encoded files match the recorded decode checks')
 print('For a fresh animation test open verify_action.py in Blender as described in README.md.')
if __name__=='__main__':validate(ROOT)

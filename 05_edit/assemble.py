"""Daybell | an editable, sample-accurate cut list for FFmpeg and Python 3.10+.
Run from this package. Select the output with trial, sheet, proxies, master or compare.
Use a clean folder or the --out option for a new export. No network or external assets.
"""
from pathlib import Path
import argparse,hashlib,shutil,struct,subprocess as sp,tempfile,json,wave,re,os,sys
SHOTS=[[1,108,"THE HUSH"],[109,218,"MIND THE STEP"],[219,425,"OVER THE CREST"],[426,576,"ONE LITTLE NOTE"]]
FPS,SAMPLES=24,2000
ROOT=Path(__file__).resolve().parents[1]
def ffmpeg():
 p=shutil.which("ffmpeg")
 if not p:
  import imageio_ffmpeg
  p=imageio_ffmpeg.get_ffmpeg_exe()
 return p
FF=[ffmpeg(),'-nostdin','-loglevel','error','-hide_banner','-xerror','-filter_threads','2','-filter_complex_threads','2','-threads','2']
def png(root,f):
 j=next(j for j,(a,b,_) in enumerate(SHOTS,1) if a<=f<=b)
 return root/'04_render'/f'SH{j:02d}'/f'frame_{f:04d}.png'
def payload(p):
 data=p.read_bytes()
 if not (data[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>IIBB',data[16:26])==(1280,720,16,2) and data[-12:]==bytes.fromhex('0000000049454e44ae426082')):
  raise ValueError('Not a full RGB16 render: '+p.name)
 return data
def checkwav(root):
 p=root/'06_audio'/'Mix.wav'
 with wave.open(str(p)) as s:
  assert (s.getframerate(),s.getsampwidth(),s.getnchannels(),s.getnframes())==(48000,2,2,576*SAMPLES)
 return str(p)
def pipe_images(root,seq,extra,tmp):
 cmd=FF+['-f','image2pipe','-framerate',str(FPS),'-vcodec','png','-i','pipe:0']+extra+['-n',str(tmp)]
 with tempfile.TemporaryFile() as log:
  proc=sp.Popen(cmd,stdin=sp.PIPE,stderr=log,stdout=sp.DEVNULL)
  try:
   for f in seq:proc.stdin.write(payload(png(root,f)))
  except BrokenPipeError:pass
  finally:
   try:proc.stdin.close()
   except BrokenPipeError:pass
   proc.wait()
  if proc.returncode:
   log.seek(0)
   raise RuntimeError(log.read().decode('utf-8','replace')[-1200:])
def decode(p,count,proxy=False):
 data=sp.check_output(FF+['-i',str(p),'-map','0:v:0','-fps_mode','passthrough','-threads','2','-f','framehash','-hash','sha256','-']).decode('ascii')
 records=[[v.strip() for v in line.split(',')] for line in data.splitlines() if line and line[0]!='#']
 assert len(records)==count and all(int(r[2])==i and int(r[3])==1 for i,r in enumerate(records))
 assert '#tb 0: 1/24' in data and ('640x360' if proxy else '1280x720') in data
 samples=sp.check_output(FF+['-i',str(p),'-map','0:a:0','-ar','48000','-ac','2','-f','s16le','-'])
 n=len(samples)//4
 if abs(n-count*SAMPLES)>=1024:raise ValueError((n,count*SAMPLES))
 return {'frames':len(records),'distinct':len(set(r[-1] for r in records)),'fps':24,'seconds':count/24,'decoded_samples_per_channel':n,'source_samples':count*SAMPLES,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
def reserve(dst):
 dst.parent.mkdir(parents=True,exist_ok=True)
 tmp=dst.with_name(dst.stem+'.part'+dst.suffix)
 if dst.exists() or tmp.exists():raise FileExistsError('Use a new output directory for '+dst.name)
 return tmp
def export(root,dst,a,b,proxy=False):
 if not 1<=a<=b<=576:raise ValueError((a,b))
 tmp=reserve(dst)
 geom='640:360' if proxy else '1280:720'
 extra=['-i',checkwav(root),'-map','0:v:0','-map','1:a:0','-map_metadata','-1',
 '-vf',f'scale={geom}:flags=lanczos+accurate_rnd:out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1',
 '-af',f'atrim=start_sample={(a-1)*SAMPLES}:end_sample={b*SAMPLES},asetpts=PTS-STARTPTS',
 '-c:v','libx264','-preset','fast','-threads','2','-crf',('25' if proxy else '16'),'-g','48',
 '-colorspace','bt709','-color_primaries','bt709','-color_trc','iec61966-2-1','-color_range','tv',
 '-c:a','aac','-ar','48000','-b:a',('96k' if proxy else '192k'),'-movflags','+faststart']
 pipe_images(root,range(a,b+1),extra,tmp)
 report=decode(tmp,b-a+1,proxy)
 tmp.rename(dst)
 print(json.dumps(dict(name=dst.name,start=a,end=b,**report)),flush=True)
 return report
def sheet(root,dst,seq=None,cols=3,w=416):
 if seq is None:seq=[f for a,b,_ in SHOTS for f in (a,(a+b)//2,b)]
 tmp=reserve(dst)
 rows=(len(seq)+cols-1)//cols
 h=w*9//16
 filters=f'scale={w}:{h}:flags=lanczos,format=rgb24,tile={cols}x{rows}:nb_frames={len(seq)}:padding=4:margin=4:color=0x122735'
 pipe_images(root,seq,['-vf',filters,'-map_metadata','-1','-frames:v','1','-threads','2','-update','1'],tmp)
 assert struct.unpack('>II',tmp.read_bytes()[16:24])==(w*cols+4*(cols+1),h*rows+4*(rows+1))
 tmp.rename(dst)
 print('Sheet',dst.name,len(seq),flush=True)
def compare(root,movie,folder):
 for j,(a,b,_) in enumerate(SHOTS,1):
  f=(a+b)//2
  dst=folder/f'SH{j:02d}-f{f:04d}.png'
  tmp=reserve(dst)
  filt='[0:v]format=rgb24,setsar=1[L];[1:v]scale=1280:720:in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24,setsar=1[R];[L][R]hstack=inputs=2[out]'
  sp.run(FF+['-i',str(png(root,f)),'-ss',f'{(f-1)/24:.9f}','-i',str(movie),'-filter_complex',filt,'-map','[out]','-map_metadata','-1','-frames:v','1','-threads','2','-update','1','-n',str(tmp)],check=True)
  assert struct.unpack('>II',tmp.read_bytes()[16:24])==(2560,720)
  tmp.rename(dst)
  print('Pair',dst.name,flush=True)
def run(root,out,modes):
 preview=out/'08_preview'
 master=out/'07_output'/'Daybell.mp4'
 for mode in modes:
  if mode=='trial':export(root,preview/'Daybell-trial.mp4',219,425)
  elif mode=='sheet':sheet(root,preview/'Contact-12.png')
  elif mode=='master':export(root,master,1,576)
  elif mode=='proxies':
   for j,(a,b,_) in enumerate(SHOTS,1):export(root,preview/'proxies'/f'SH{j:02d}.mp4',a,b,True)
  elif mode=='compare':compare(root,master,preview/'comparison')
  else:raise ValueError(mode)
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('mode',nargs='+',choices=['trial','sheet','master','proxies','compare'])
 parser.add_argument('--out',type=Path,default=ROOT/'rebuild')
 args=parser.parse_args()
 run(ROOT,args.out.resolve(),args.mode)

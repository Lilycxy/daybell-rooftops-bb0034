"""Daybell | render the active file's complete RGB 16-bit sequence in four shot directories."""
from pathlib import Path
import os,sys,struct,time,shutil,hashlib,ctypes,json
import bpy
def fine(p):
 if not p.is_file():return False
 if p.stat().st_size<1000:return False
 with p.open('rb') as f:
  a=f.read(26);f.seek(-12,2);b=f.read()
 return len(a)==26 and a[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>IIBB',a[16:26])==(1280,720,16,2) and b==bytes.fromhex('0000000049454e44ae426082')
def headroom():
 if os.name!='nt':return 16384
 class M(ctypes.Structure):
  _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ['total','avail','cp','ca','vp','va','e']]
 m=M();m.length=ctypes.sizeof(m)
 if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):return 0
 return min(m.avail,m.ca)//1048576
def render(root,args):
 p=root/'01_project'/'Daybell.blend'
 safe=root/'08_preview'/'checks.json'
 if safe.exists():
  assert hashlib.sha256(p.read_bytes()).hexdigest()==json.loads(safe.read_text('utf-8'))['sha256']
 bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)
 s=bpy.context.scene
 assert s.render.engine=='BLENDER_EEVEE_NEXT' and s.eevee.taa_render_samples==16 and s.render.image_settings.color_depth=='16'
 assert s.render.resolution_percentage==100 and s.render.fps==24 and s.frame_end==576
 markers=sorted(s.timeline_markers,key=lambda m:m.frame)
 assert [m.frame for m in markers]==[1,109,219,426]
 sr=[range(m.frame,markers[i+1].frame if i<3 else 577) for i,m in enumerate(markers)]
 allframes=[(j,f) for j,r in enumerate(sr,1) for f in r]
 keys=[(j,f) for j,r in enumerate(sr,1) for f in (r[0],r[(len(r)-1)//2],r[-1])]
 todo=list(keys)
 if '--samples' not in args:todo+=[z for z in allframes if 219<=z[1]<=425 and z not in todo]
 if '--samples' not in args and '--tryout' not in args:todo+=[z for z in allframes if z not in todo]
 n=0;skip=0;t0=time.monotonic()
 for j,f in todo:
  name=root/'04_render'/('SH%02d'%j)/('frame_%04d.png'%f)
  if fine(name):skip+=1;continue
  if name.exists():raise FileExistsError('Check incomplete frame '+str(f))
  name.parent.mkdir(exist_ok=True,parents=True)
  if shutil.disk_usage(name.parent).free<4*1024**3 or headroom()<1160:
   print('PAUSE memory/disk',n,headroom(),flush=True);break
  t=time.monotonic()
  s.frame_set(f);assert s.camera==markers[j-1].camera
  s.render.filepath=str(name)
  bpy.ops.render.render(write_still=True)
  assert fine(name)
  n+=1
  print('DONE',j,f,'seconds',round(time.monotonic()-t,2),'fresh',n,'free MiB',headroom(),flush=True)
  if n>=3 and (time.monotonic()-t)>45:
   print('PAUSE render time',n,flush=True);break
 print('RENDERED',n,'skipped',skip,'plan',len(todo),'elapsed seconds',round(time.monotonic()-t0,2),flush=True)
if __name__=='__main__':render(Path(__file__).resolve().parent,sys.argv)

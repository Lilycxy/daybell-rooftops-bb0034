"""Daybell | run from Blender 4.5 with --background --disable-autoexec --python verify_action.py.
Checks the saved scene, not the author's motion generator. Does not write or render.
"""
import bpy,sys,math,json,hashlib
import numpy as np
from pathlib import Path
from mathutils import Vector,Matrix
T=576;PADS=('Cinder','Pine')
starts=[1,109,219,426]
def run(strict=True):
 sc=bpy.context.scene; D=bpy.data;O=D.objects
 sc.frame_set(1);dg=bpy.context.evaluated_depsgraph_get()
 markers=sorted(sc.timeline_markers,key=lambda m:m.frame)
 assert [m.frame for m in markers]==starts
 assert all(m.camera and m.camera.animation_data and m.camera.animation_data.action for m in markers)
 assert len(set(m.camera.name for m in markers))==4
 assert (sc.frame_start,sc.frame_end,sc.render.fps,sc.render.fps_base)==(1,T,24,1.)
 assert (sc.unit_settings.system,sc.unit_settings.scale_length)==('METRIC',1.)
 assert (sc.render.resolution_x,sc.render.resolution_y,sc.render.resolution_percentage)==(1280,720,100)
 assert sc.render.image_settings.file_format=='PNG' and sc.render.image_settings.color_depth=='16'
 assert sc.render.filepath.replace(chr(92),'/')=='//../04_render/SH01/frame_'
 assert not D.libraries and not D.texts and not D.sounds and not D.cache_files
 assert not [i for i in D.images if i.filepath and not i.packed_file]
 assert not [m for m in D.movieclips]
 assert not [a for a in D.actions if a.users==0]
 assert len(D.armatures)==2 and all(len(a.bones)==15 for a in D.armatures)
 for g in PADS:
  arm=O['RIG | '+g]
  assert arm.animation_data and arm.animation_data.action
  assert arm.animation_data.action.frame_range[1]==576
  assert all(arm.data.bones[n].parent.name=='Coat' for n in ['Sleeve.R','Sleeve.L','Head'])
 assert not list(bpy.utils.blend_paths(absolute=False,packed=False,local=True))
 assert not [x for x in D.meshes if not x.users]
 assert not sc.rigidbody_world and not [m for o in O for m in o.modifiers if m.type in {'FLUID','CLOTH','PARTICLE_SYSTEM','DYNAMIC_PAINT','NODES'}]
 assert sc.render.engine=='BLENDER_EEVEE_NEXT' and sc.eevee.taa_render_samples==16
 assert sc.view_settings.view_transform=='AgX' and sc.view_settings.look=='AgX - Medium High Contrast'
 assert abs(sc.view_settings.exposure+.65)<.0001
 assert all(m.camera.data.dof.use_dof for m in markers)
 def sample(mesh):
  ev=mesh.evaluated_get(dg);m=ev.to_mesh()
  v=np.empty((len(m.vertices),3),np.float32);m.vertices.foreach_get('co',v.reshape(-1))
  ev.to_mesh_clear()
  return np.column_stack((v,np.ones(len(v))))
 def world(o):return np.asarray(o.matrix_world,dtype=np.float64)
 def low(k,x,t,p):
  x=float(x)
  if k not in lows or x<lows[k][0]:lows[k]=(x,t,p)
 def high(k,x,t,p):
  x=float(x)
  if k not in highs or x>highs[k][0]:highs[k]=(x,t,p)
 def to_anchor(node):
  local=world(node);inv=np.linalg.inv(local);out=[]
  for c in node.children_recursive:
   if c.type not in ('MESH','CURVE'):continue
   out.append(sample(c)@(inv@world(c)).T)
  return np.concatenate(out,axis=0)
 def bounded(obj,cam):
  v=cam.matrix_world.inverted()@obj.matrix_world.translation
  if v.z>=0:return -1.
  slope=.5*cam.data.sensor_width/cam.data.lens
  return min(.5-abs(v.x/(2*slope*v.z)),.5-abs(v.y/(2*slope*v.z*9/16)))
 def kingap(ang):
  # Shell meridian. Distance to the spherical striker measured inside its local frame.
  P=np.array([[.294,.032],[.278,.087],[.237,.145],[.215,.161],[.106,.186],[-.075,.198],[-.161,.215],[-.228,.238],[-.275,.267],[-.286,.272]])
  u=P[1:]-P[:-1];v=ang-P[:-1];r=np.clip((v*u).sum(axis=1)/(u*u).sum(axis=1),0.,1.)
  return float(np.linalg.norm(v-r[:,None]*u,axis=1).min()-.083)
 frame=O['Frame | load carrier'];cap=O['Threshold | cap']
 H=max((cap.matrix_world@Vector(x)).z for x in cap.bound_box)
 W=max((cap.matrix_world@Vector(x)).x for x in cap.bound_box)
 assert abs(H-.312)<.0001 and abs(W-.199)<.0001
 shoes={};limbs={};grips={};knock=O['Clapper | center'];bell=O['Bell | shell local']
 skids={o.name:(o,sample(o)) for o in O if o.name.startswith('Skid | shoe')}
 assert len(skids)==4
 feet={};blades={};held={}
 for actor in PADS:
  for n in ('L','R'):
   label=actor+'.'+n
   shoe=O[actor+' | Boot.'+n]
   for q in ('Boot','Calf','Thigh'):
    node=O[actor+' | '+q+'.'+n]
    limbs[node.name]=(node,to_anchor(node))
   shoes[label]=shoe
   a=O[actor+' | hold.'+n];b=O[actor+' | target.'+n]
   grips[label]=(a,b)
   hand=O[actor+' | Hand.'+n]
   cuff=O[actor+' | Cuff.'+n]
   simple=[c for c in hand.children if c.type in {'MESH','CURVE'}]
   held[label]=(hand,np.concatenate([sample(c)@(np.linalg.inv(world(hand))@world(c)).T for c in simple],axis=0),cuff,to_anchor(cuff))
   arms=[c for c in hand.children if c.name.startswith('Digit | fold')]
   assert len(arms)==4
   for q in arms:blades[(label,q.name)]=(q,to_anchor(q))
 lows={};highs={};records={};touches=[];crossed=[];contacts=0;anchors=0;vertices=0
 strikes=[];hold={};steps={k:[] for k in shoes}
 for t in range(1,T+1):
  sc.frame_set(t)
  mark=next(m for m in reversed(markers) if m.frame<=t)
  assert sc.camera==mark.camera
  xf=world(frame)
  z=xf[2,3];xc=xf[0,3];y=xf[1,3]
  if t in (1,59,68,76,83,100,107,113,145,179,200,219,227,245,257,265,295,309,325,345,355,367,380,385,410,426,488,502,520,532,533,550,558,576):
   records[t]=dict(x_m=round(xc,6),load_z_m=round(z,6),pitch_deg=round(math.degrees(frame.rotation_euler.y),5))
  if 219<=t<=425:
   for actor in PADS:
    for k in ['Head','Boot.L','Boot.R']:low('shot_3_joint_margin',bounded(O[actor+' | '+k],sc.camera),t,actor+'/'+k)
   low('shot_3_load_margin',bounded(frame,sc.camera),t,'frame')
  low('shaft_line_height',z,t,'frame')
  # Verify both hands against the moving axes and the raised twine.
  for k,(a,b) in grips.items():
   va,vb=world(a),world(b)
   if 55<=t<=538:
    err=np.linalg.norm(va[:3,3]-vb[:3,3])
    high('palm_axis_m',err,t,k);high('grip_rotation_error',abs(1-np.dot(va[:3,0],vb[:3,0])),t,k)
    contacts+=1
   hand,data,cuff,cloth=held[k]
   inv0=np.linalg.inv(vb)
   for o,pieces,kind in [(hand,data,'palm_thumb'),(cuff,cloth,'cuff')]:
    rel=pieces@(inv0@world(o)).T
    dr=np.linalg.norm(rel[:,1:3],axis=1)-.031
    low(kind+'_to_rail_m',dr.min(),t,k)
    if 62<=t<=531:high(kind+'_max_gap_m',dr.min(),t,k)
   for (label,name),(node,data) in blades.items():
    if label!=k:continue
    v=data@(inv0@world(node)).T
    radial=np.sqrt((v[:,1:3]**2).sum(axis=1))-.031
    low('finger_to_leather_m',radial.min(),t,label+name)
    if 62<=t<=531:high('wrapped_finger_gap_m',radial.min(),t,label+name)
  fmin=2.;fmax=-2.;xmin=88.;xmax=-88.;feet.clear()
  for part,(node,data) in limbs.items():
   v=data@world(node)[:3].T
   vertices+=len(v);x=np.abs(v[:,0]);z0=v[:,2];inside=x<=W+.00005
   low('legs_to_deck_m',z0.min(),t,part)
   if np.any(inside):low('shoe_ridge_m' if 'Boot' in part else 'leg_ridge_m',z0[inside].min()-H,t,part)
   if 'Boot' in part:
    k=part.split(' |')[0]+part[-2:];w0=world(node)[:3,3]
    lift=w0[2]-.084-(H if abs(w0[0])<W else 0)
    if abs(lift)<.0001 and ((abs(w0[0])+.175<=W) or (abs(w0[0])>.39)):
     if k in hold:
      high('planted_ankle_motion_m',np.linalg.norm(w0-hold[k]),t,k)
      anchors+=1
     else:steps[k].append([t,round(float(w0[0]),5),round(float(w0[2]-.084),5)])
     hold[k]=w0.copy()
    elif k in hold:hold.pop(k)
    feet[k]=round(float(w0[2]-.084),5)
  for q,(node,data) in skids.items():
   v=data@world(node)[:3].T;z0=v[:,2];inside=np.abs(v[:,0])<=W+.00005
   fmin=min(fmin,z0.min());fmax=max(fmax,z0.min());xmin=min(xmin,v[:,0].min());xmax=max(xmax,v[:,0].max())
   low('skids_to_tiles_m',z0.min(),t,q)
   if v[:,0].min()<=W and v[:,0].max()>=-W:
    # Conservative bound using the lowest vertex of the entire overlapping shoe.
    low('skid_crest_bound_m',z0.min()-H,t,q)
    crossed.append(t)
   if np.any(inside):low('skids_to_ridge_m',z0[inside].min()-H,t,q)
  if 84<=t<=531:low('during_carry_minimum_m',fmin,t,'frame')
  if t<=59 or t>=532:high('seated_skids_m',max(abs(fmin),abs(fmax)),t,'frame')
  c=np.linalg.inv(world(bell))@world(knock)[:,3]
  gap=kingap(np.array([c[2],math.hypot(*c[:2])]))
  if gap<.001:strikes.append(t)
  low('striker_to_shell_m',gap,t,'bell')
  if t in records:records[t].update(skids_min_m=round(float(fmin),5),skids_max_m=round(float(fmax),5),sole_m=feet.copy(),striker_gap_mm=round(gap*1000,4))
  if t%144==0:print('Checked',t,'frames',flush=True)
 seen=sorted(set(crossed));start=records[1]['x_m'];end=records[T]['x_m']
 r={'blender':bpy.app.version_string,'engine':sc.render.engine,'duration':24,'markers':starts,'bones':[len(a.bones) for a in D.armatures],
    'mesh_objects':len([o for o in O if o.type=='MESH']),'meshes':len(D.meshes),'cameras':len(D.cameras),'materials':len(D.materials),'actions':len(D.actions),
    'sha256':hashlib.sha256(Path(D.filepath).read_bytes()).hexdigest() if D.filepath else None,
    'marker_checks':T,'leg_vertex_samples':vertices,'palm_contacts':contacts,'plant_checks':anchors,'start_x_m':start,'end_x_m':end,'stride_landings':steps,
    'obstacle_m':[round(W*2,5),round(H,5)],'skids_over_crest':[seen[0],seen[-1]],'overlap_frames':len(seen),'bell_taps':strikes,'minima':lows,'maxima':highs,'readings':records}
 print('RESULT '+json.dumps(r,ensure_ascii=True,separators=(',',':')),flush=True)
 if strict:
  assert abs(end-start-4.8)<.0001
  assert seen[0]>218 and seen[-1]<426 and strikes==[533]
  assert contacts==4*(538-55+1) and anchors>=1100
  # Leather radius 31 mm, plus the 2.5 mm raised whipping. One millimetre tolerance.
  for lo,hi in [('finger_to_leather_m','wrapped_finger_gap_m'),('palm_thumb_to_rail_m','palm_thumb_max_gap_m')]:
   assert lows[lo][0]>.0015 and highs[hi][0]<.0035
  assert lows['cuff_to_rail_m'][0]>.003
  assert all(len(s)==6 for s in steps.values()),steps
  assert all(highs[k][0]<.001 for k in ['grip_rotation_error','palm_axis_m','planted_ankle_motion_m','seated_skids_m'])
  assert all(lows[k][0]>=-.001 for k in ['legs_to_deck_m','shoe_ridge_m','leg_ridge_m','skids_to_tiles_m','striker_to_shell_m'])
  assert lows['skid_crest_bound_m'][0]>.06 and lows['during_carry_minimum_m'][0]>.0
  assert all(lows[k][0]>.0 for k in ['shot_3_joint_margin','shot_3_load_margin'])
  print('PASS | four hands, planted feet, ridge, bell strike and camera checks')
 return r
if __name__=='__main__':
 source=Path(__file__).resolve().parent/'01_project'/'Daybell.blend'
 if not source.is_file():raise FileNotFoundError('Run the checker in the extracted directory next to 01_project.')
 bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
 run()

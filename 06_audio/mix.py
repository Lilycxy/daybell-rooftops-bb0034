"""Daybell. Rebuild the stereo print and isolated tracks from nine local Foley sources.
Python 3.10+ and NumPy. This script never connects to the network and will not replace existing exports.
"""
from pathlib import Path
import json, wave, sys
import numpy as np
F=48000; S=24*F
def linear(x):return 10**(x/20)
def seconds(f):return (f-1)/24
def read(p):
 with wave.open(str(p),'rb') as h:
  assert h.getnchannels()==1 and h.getsampwidth()==2 and h.getframerate()==F
  return np.frombuffer(h.readframes(h.getnframes()),'<i2').astype(float)/32768.
def write(p,a):
 b=np.round(a*32767).clip(-32767,32767).astype('<i2')
 with p.open('xb') as f:
  with wave.open(f,'wb') as h:
   h.setnchannels(2);h.setframerate(F);h.setsampwidth(2);h.writeframes(b.tobytes())
def filter_clip(v,low,high):
 n=len(v);nfft=1<<(n+512).bit_length()
 # A zero-phase low cut and low pass. Padded transforms keep the ends from wrapping.
 t=np.fft.rfftfreq(nfft,1/F);z=np.fft.rfft(v,nfft)
 z*=1/np.sqrt(1+(low/np.maximum(t,1))**6)/np.sqrt(1+(t/high)**8)
 z[0]=0.;return np.fft.irfft(z,nfft)[:n]
def mix(source,out,refgain):
 out=Path(out);out.mkdir(parents=True,exist_ok=True)
 stems={k:np.zeros((S,2),dtype=np.float64) for k in ['Air','Steps','Timber','Bell']}
 clips={f.stem:read(f) for f in Path(source).glob('*.wav')}
 assert set(clips)=={'2703','0840','3053','0865','0606','0514','0659','1633','1588'}
 cues=[]
 def lay(track,frame,code,start,stop,rate,db,pan,hi=8500,lo=70,peak=None,note='',fadein=.008,fadeout=.045):
  src=clips[code];a=src[round(F*start):round(F*stop)].copy()
  assert len(a)>64 and 0<=start<stop and rate>0
  u=np.arange(0,len(a)-1,rate)
  x=np.interp(u,np.arange(len(a)),a)
  x=filter_clip(x,lo,hi)
  for sec,d in [(fadein,x),(fadeout,x[::-1])]:
   count=min(round(sec*F),len(d)//2);d[:count]*=np.linspace(0,1,count)**1.5
  x=x*linear(db)/max(1e-8,np.max(abs(x)))
  time=seconds(frame)-(0 if peak is None else (peak-start)/rate)
  offset=round(time*F);a=max(0,-offset);b=min(len(x),S-offset)
  assert b>a
  u0=.25*np.pi*(1+pan)
  stems[track][offset+a:offset+b]+=x[a:b,None]*np.array([np.cos(u0),np.sin(u0)])
  cues.append(dict(frame=frame,track=track,source=code,from_s=start,to_s=stop,speed=rate,peak_dB=db,pan=pan,lowcut_Hz=lo,highcut_Hz=hi,source_sync_s=peak,note=note))
 # The roof wakes up slowly. Use two non-overlapping sections of the same outdoor take.
 lay('Air',1,'0659',8.15,32.92,1.01,-24.8,-.72,5730,95,None,'Canopy, east',.4,.4)
 lay('Air',1,'0659',43.31,67.36,.97,-25.3,.68,5100,92,None,'Canopy, west',.5,.4)
 for n,(f,x,db,pan) in enumerate([(5,2.285,-32,-.41),(90,33.15,-31,-.12),(158,45.19,-33,.43),(268,19.114,-33,-.57),(365,53.62,-32,.46),(475,29.12,-35,.12)]):
  lay('Air',f,'1633',x,x+1.22,.80+n*.041,db,pan,4920,223,None,'Cloth in the breeze',.22,.32)
 # Hold the breeze below the frame knock, leave a clean opening for the bronze.
 t=np.arange(S)/F
 env=np.interp(t,[0,2,3.85,5.2,8.5,9.2,9.7,12.2,17.5,20,21.28,21.8,22.24,22.72,24],
   [1.,.77,.83,.69,.51,.32,.46,.72,.62,.96,.60,.19,.19,.36,.66])
 stems['Air']*=env[:,None]
 # Flat tiles, accents on the two step-ups and the two landings. Anchor the attacks to the soles.
 floor=[.4356,1.1358,2.5083,3.2125,6.8237,7.5566,8.2704,8.9929]
 rock=[.7132,1.5381,2.3123,8.3034,9.8505,12.0085,15.0761,17.974,20.1334]
 feet=[(139,141),(179,181),(217,219),(277,279),(311,313),(345,347),(383,385),(419,421),(453,455),(484,486)]
 for j,row in enumerate(feet):
  for i,f in enumerate(row):
   near=i==0
   pan=(.22 if j<3 else .49) if near else (-.37 if j<3 else -.54)
   accented=(near and j in [1,2]) or (not near and j in [6,7])
   pitch=(1.035 if near else .851)+.031*(j%3)
   mark=floor[(j*5+2*i)%len(floor)]
   if j%2==i or accented:
    lay('Steps',f,'0514',mark-.091,mark+.236,pitch,-18.3 if accented else -19.3,pan,3700,52,mark,'Stone, heel',.018,.075)
   x=rock[(3*j+(2 if near else 4)+j//3)%len(rock)]
   level=(-12.1 if accented else -16.5)+(.16 if near else -.78)+(.54 if j in [1,2] else 0.)
   lay('Steps',f,'0606',x-.083,x+.285,pitch,level,pan,6750,78,x,'Crest step' if accented else 'Hard sole',.008,.088)
 # The first lift only rises a few centimetres. Let it land with a short, solid low knock.
 def knock(f,rate,level,pan):
  lay('Timber',f,'1588',.002,.316,rate,level,pan,5400,52,.0324,'Wood hit',.003,.086)
 def rasp(f,j,rate,level,pan):
  p=[3.946,5.639,7.165,12.214,12.751,31.7383,34.374,34.8612][j%8]
  lay('Timber',f,'0865',p-.208,p+.24,rate,level-3.5,pan,4930,171,p,'Strain in the binding',.064,.096)
 def creak(f,x,vol,pan):
  lay('Timber',f,'3053',.115,.843,x,vol,pan,4120,67,.325,'Timber flex',.093,.145)
 rasp(39,1,.78,-26,.25);rasp(51,0,.73,-17,-.38);rasp(55,6,.64,-18,.34)
 creak(62,.63,-19,-.30);rasp(67,7,.48,-20,.28)
 knock(76,.47,-11.4,-.08);knock(76,.78,-21.0,.16)
 creak(88,.54,-17.2,.25);rasp(94,4,.59,-18,-.29);rasp(104,0,.63,-22,.26)
 for n,f in enumerate([128,162,178,207,223,241,258,284,318,339,351,375,389,415,437,471,495,515,527,541]):
  rasp(f,2*n+n//3,.53+.063*(n%4),(-18 if f in (223,241,515,527) else -23),(-.36 if n%2 else .39))
 creak(221,.469,-22.3,-.33);creak(238,.70,-18,.27);creak(361,.53,-22.5,.24);creak(506,.51,-21.4,-.33)
 knock(532,.424,-15.8,-.12);knock(532,.718,-20,.12)
 # One genuine metal impact only. The long decay follows the flock off screen.
 lay('Bell',533,'2703',.007,.912,.358,-21.4,-.025,6350,100,.0424,'Single bronze strike',.004,.164)
 # The flock leaves in a ragged wave, with the nearer wingbeat a fraction ahead.
 for offset,replay,pan,db in [(0,.978,-.49,-15.8),(4,.852,.3,-16.6),(11,1.114,.06,-19.3),(18,.999,.51,-20.7)]:
  lay('Air',537+offset,'0840',.068,1.75,replay,db-5.9,pan,8500,183,.1577,'Wings lifting',.024,.3)
 for name,arr in stems.items():
  if name!='Air':
   clean=arr.copy()
   for shift,magnitude in [(1424,.129),(2651,.078),(3641,.054),(6453,.038),(9192,.028),(14114,.016)]:
    arr[shift:]+=magnitude*clean[:-shift,::-1]
  arr*=linear(refgain)
  arr[-int(.14*F):]*=np.linspace(1,0,int(.14*F))[:,None]
 # A shared, look-ahead envelope retains the balance of the four stems, including at peak impacts.
 best=np.maximum(np.abs(sum(stems.values())),np.maximum.reduce([np.abs(x) for x in stems.values()])).max(axis=1)
 blocks=best.reshape((-1,48)).max(axis=1)
 delta=np.maximum(0,20*np.log10(np.maximum(1e-7,blocks))+2.9)
 red=delta.copy()
 for lag in range(1,144):
  red[lag:]=np.maximum(red[lag:],delta[:-lag]*np.exp(-lag/55))
 for lag in range(1,12):
  red[:-lag]=np.maximum(red[:-lag],delta[lag:]*(1-lag/12))
 red=np.maximum(red,np.maximum(np.roll(red,1),np.roll(red,-1)))
 red=np.interp((np.arange(S)-24)/48,np.arange(len(red)),red)
 g=10**(-red/20)
 for name,arr in stems.items():
  arr*=g[:,None]
  assert np.max(abs(arr))<1,(name,np.max(abs(arr)))
  write(out/(name+'.wav'),arr)
 master=sum(stems.values());pk=float(np.max(abs(master)))
 assert pk<.99,pk
 write(out/'Mix.wav',master)
 data=dict(rate=F,samples=S,reference_gain_dB=refgain,peak=pk,cues=sorted(cues,key=lambda e:e['frame']))
 with (out/'cues.json').open('x',encoding='utf8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2)
 print('mix',len(cues),round(20*np.log10(pk),2),'dBFS / rms',round(20*np.log10(np.mean(master**2)**.5),2))
if __name__=='__main__':
 here=Path(__file__).resolve().parent
 mix(here/'foley',here/'rebuilt',15.7)

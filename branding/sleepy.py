#!/usr/bin/env python3
"""Draws the PuzzleOS logo, the sleepy one: one shape in five styles (ink, airbrush, pixels, woodcut, outlines).
sleepy.py OUTDIR   needs numpy, opencv and pillow. SPDX-License-Identifier: Apache-2.0"""
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image

OUT = sys.argv[1]
S=1400;yy,xx=np.mgrid[0:S,0:S].astype(np.float32);X=(xx+.5)/S*2.2-1.1;Y=(yy+.5)/S*2.2-1.1
def rot(a,cx=0,cy=0):
    c,s=math.cos(math.radians(a)),math.sin(math.radians(a));return (X-cx)*c+(Y-cy)*s+cx,-(X-cx)*s+(Y-cy)*c+cy
circ=lambda P,x,y,r:np.hypot(P[0]-x,P[1]-y)-r
def cap(P,a,b,r0,r1):
    dx,dy=b[0]-a[0],b[1]-a[1];h=np.clip(((P[0]-a[0])*dx+(P[1]-a[1])*dy)/(dx*dx+dy*dy),0,1);return np.hypot(P[0]-a[0]-h*dx,P[1]-a[1]-h*dy)-(r0+(r1-r0)*h)
def box(P,x,y,w,h,r):
    qx,qy=np.abs(P[0]-x)-w+r,np.abs(P[1]-y)-h+r;return np.hypot(np.maximum(qx,0),np.maximum(qy,0))+np.minimum(np.maximum(qx,qy),0)-r
def smin(a,b,k):h=np.clip(.5+.5*(b-a)/k,0,1);return b+(a-b)*h-k*h*(1-h)
smax=lambda a,b,k:-smin(-a,-b,k)
al=lambda d:np.clip(.5-d*S/2.2,0,1)
def sdm(m):b=(m>.5).astype(np.uint8);return (cv2.distanceTransform(1-b,cv2.DIST_L2,5)-cv2.distanceTransform(b,cv2.DIST_L2,5))*2.2/S
flat=lambda a,c:np.dstack([np.full((S,S),v,np.float32) for v in c]+[a*255]).astype(np.uint8)
def over(*L):
    o=Image.new('RGBA',(S,S),(0,0,0,0))
    for l in L:o.alpha_composite(Image.fromarray(l,'RGBA'))
    return o
PU=(134,58,196);DK=(60,18,98);LT=(214,170,255)
rg=np.random.default_rng(7)
def noise(s):n=cv2.GaussianBlur(rg.normal(0,1,(S//4,S//4)).astype(np.float32),(0,0),s/4);n=cv2.resize(n,(S,S),interpolation=cv2.INTER_CUBIC);return n/n.std()
N1,N2,N3=noise(60),noise(22),noise(5)
P0=rot(-7);w=(P0[0]+.026*np.sin(P0[1]*4.6+.3)+.007*N1,P0[1]+.028*np.sin(P0[0]*3.8+1)+.007*np.roll(N1,300,0))
def body():
    b=box(w,0,.17,.60,.57,.13)
    n=smin(cap(w,(.06,-.36),(.08,-.55),.12,.088),cap(w,(.08,-.55),(.17,-.66),.088,.09),.03);b=smin(b,n,.05);b=smin(b,circ(w,.23,-.765,.215),.03)
    b=smin(b,cap(w,(-.55,.28),(-.72,.33),.092,.085),.04);b=smin(b,circ(w,-.865,.375,.185),.03)
    s=smin(circ(w,.36,.38,.165),cap(w,(.46,.38),(.8,.39),.066,.085),.03);b=smax(b,-s,.02)
    s=smin(circ(w,-.06,.64,.125),cap(w,(-.06,.72),(-.08,1.),.07,.10),.03);return smax(b,-s,.02)
D=body();EX,EY=-.10,.06;ew=(P0[0]+.012*N1,P0[1]+.01*N1)
eye=np.hypot((ew[0]-EX)/1.12,(ew[1]-EY)/.98)-.275;ll=EY+.015-.12*(P0[0]-EX)+.10*((P0[0]-EX)/.3)**2*.5;lid=np.maximum(eye,P0[1]-ll);opn=np.maximum(eye,ll-P0[1]);pup=np.maximum(circ(P0,EX+.045,EY+.135,.105),ll-P0[1]);gl=circ(P0,EX+.005,EY+.095,.03)
def arc(cx,cy,r,a0,a1,wd,sq=1.):
    t=np.degrees(np.arctan2((P0[1]-cy)/sq,P0[0]-cx));q=np.clip((t-a0)/(a1-a0),0,1);k=wd*np.maximum(np.sin(np.pi*q),0)**.6;return np.where((t>a0)&(t<a1),np.abs(np.hypot(P0[0]-cx,(P0[1]-cy)/sq)-r)-k,9.).astype(np.float32)
bags=np.minimum(arc(EX,EY+.02,.335,40,140,.016),arc(EX+.01,EY+.03,.40,62,122,.011));brow=arc(EX,EY+.05,.375,-140,-52,.017)
def light(R=.42,sm=26):
    b=(D<0).astype(np.uint8);d=cv2.GaussianBlur(cv2.distanceTransform(b,cv2.DIST_L2,5)*2.2/S,(0,0),8);t=np.clip(d/R,0,1);h=cv2.GaussianBlur(R*.8*np.sqrt(np.maximum(1-(1-t)**2,0)),(0,0),sm)
    gx,gy=np.gradient(h,2.2/S,axis=1),np.gradient(h,2.2/S,axis=0);n=np.dstack([-gx,-gy,np.ones_like(h)]);n/=np.linalg.norm(n,axis=2,keepdims=True);L=np.float32([-.5,-.66,.56]);L/=np.linalg.norm(L);return np.clip((n*L).sum(2),0,1).astype(np.float32),n
V,NN=light()
INK=(26,12,34);CR=(250,240,214)
A=lambda d,c:flat(al(d),c)
def line(d,wd):return al(np.abs(d)-wd)
def ink():
    ow=.020+.014*np.clip(NN[...,0]*.8+NN[...,1]*.9,-.6,1.2)+.004*N2;ow=cv2.GaussianBlur(ow.astype(np.float32),(0,0),10);fill=np.roll(np.roll(al(D),-9,1),7,0)
    u=(X*.80+Y*.60+.010*N2)*30;tri=np.abs(u-np.round(u))*2;dk=np.clip((.60-V)*2.0,0,.86);hat=(np.clip((dk-tri)*9,0,1)*al(D)*(eye>.05))
    eo=.017+.006*N2*.5;return over(flat(fill,(146,76,196)),flat(hat,INK),A(opn,CR),flat(al(lid),(108,48,152)),A(pup,INK),flat(al(gl)*al(pup),CR),flat(line(eye,eo),INK),flat(al(np.maximum(np.abs(P0[1]-ll)-.020,eye)),INK),A(bags,INK),A(brow,INK),flat(np.clip(al(D-ow)-al(D+ow*.55),0,1),INK))
def air():
    v=np.clip((V-.12)/.88,0,1)[...,None];lo,mi,hi=np.float32((44,10,78)),np.float32((132,62,186)),np.float32((226,190,250));c=np.where(v<.55,lo+(mi-lo)*(v/.55),mi+(hi-mi)*np.maximum((v-.55)/.45,0)**1.6);c=c+N3[...,None]*3.5
    b=np.dstack([np.clip(c,0,255),al(D)*255]).astype(np.uint8);ev=np.clip(1.05-.5*np.clip((P0[1]-EY)/.3*.5+(P0[0]-EX)/.3*.5,0,1),0,1)[...,None]*np.float32((255,250,236));e=np.dstack([ev,al(opn)*255]).astype(np.uint8)
    lv=np.clip(.9-(P0[1]-EY+.25)/.4,0,1)[...,None];lc=np.dstack([np.float32((70,24,110))*(1-lv)+np.float32((186,120,226))*lv,al(lid)*255]).astype(np.uint8);sh=cv2.GaussianBlur(al(eye-.03),(0,0),22)*al(D)*.55
    return over(A(D-.022,INK),b,flat(sh,(40,10,66)),e,flat(cv2.GaussianBlur(al(np.maximum(np.abs(P0[1]-ll-.03)-.03,eye)),(0,0),10)*al(opn),(120,100,120)),lc,A(pup,(18,8,26)),flat(cv2.GaussianBlur(al(gl),(0,0),4)*al(pup),(255,255,255)),flat(line(eye,.009),INK),flat(al(np.maximum(np.abs(P0[1]-ll)-.012,eye)),INK),flat(cv2.GaussianBlur(al(bags),(0,0),4),(50,14,84)),flat(cv2.GaussianBlur(al(brow),(0,0),4),(50,14,84)))
def wood():
    r=np.hypot(X+.62,Y+.95);u=(r+.012*N2)*27;tri=np.abs(u-np.round(u))*2;wd=np.clip((V-.30)*1.35,0,.80);cut=np.clip((wd-tri)*7,0,1)*al(D+.035)*al(-(eye-.045));body_=al(D-.004*N2)*(1-cut)
    return over(flat(body_,(66,22,100)),A(opn,CR),flat(al(lid)*np.clip((np.abs(((P0[1]-EY)*24)%1-.5)*2-.35)*7,0,1),(66,22,100)),A(pup,(66,22,100)),flat(al(gl)*al(pup),CR),flat(line(eye,.016),(66,22,100)),flat(al(np.maximum(np.abs(P0[1]-ll)-.02,eye)),(66,22,100)),flat(al(bags-.004),(66,22,100)),flat(al(brow-.004),(66,22,100)))
def frame_of(mask):
    ys,xs=np.nonzero(mask>.5);cx,cy=(xs.min()+xs.max())/2,(ys.min()+ys.max())/2;r=max(xs.max()-xs.min(),ys.max()-ys.min())/2*1.03;return cx-r,cy-r,2*r
def trace(a,fr,eps=.55):
    a=cv2.GaussianBlur(a.astype(np.float32),(0,0),1.2);cs,_=cv2.findContours((a>.5).astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE);o=[];x0,y0,w=fr;f=lambda p:'%g %g'%(round((p[0]+.5-x0)/w*256,1),round((p[1]+.5-y0)/w*256,1))
    for c in cs:
        if cv2.contourArea(c)<60:continue
        p=cv2.approxPolyDP(c,eps*1.6,True)[:,0].astype(float)
        if len(p)<3:continue
        q=(p+np.roll(p,-1,0))/2;o.append('M'+f(q[-1])+''.join('Q'+f(p[i])+' '+f(q[i]) for i in range(len(p)))+'z')
    return ''.join(o).replace(' -','-')
hx=lambda c:'#%02x%02x%02x'%tuple(c)
def svg(layers,fr,n):
    s='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256"><g fill-rule="evenodd">'+''.join('<path fill="%s" d="%s"/>'%(c if isinstance(c,str) else hx(c),trace(a,fr)) for a,c in layers)+'</g></svg>\n';open(os.path.join(OUT,n),'w').write(s);
def inkparts():
    ow=.020+.014*np.clip(NN[...,0]*.8+NN[...,1]*.9,-.6,1.2)+.004*N2;ow=cv2.GaussianBlur(ow.astype(np.float32),(0,0),10);fill=np.roll(np.roll(al(D),-9,1),7,0)
    u=(X*.80+Y*.60+.010*N2)*26;tri=np.abs(u-np.round(u))*2;dk=np.clip((.58-V)*2.0,0,.84);hat=np.clip((dk-tri)*9,0,1)*al(D)*(eye>.05);eo=.018+.003*N2
    lidline=al(np.maximum(np.abs(P0[1]-ll)-.022,eye));L=[hat,line(eye,eo),lidline,al(bags),al(brow),np.clip(al(D-ow)-al(D+ow*.55),0,1),al(pup)];ink=np.max(np.stack(L),0)
    sil=np.maximum(al(D-ow),0);return sil,fill*sil,ink,al(opn),al(lid),al(gl)*al(pup)
sil,fill,inkm,op,ld,gg=inkparts();edge=np.clip((.045-sdm(sil))*S/2.2,0,1);PUR,LID=(146,76,196),(108,48,152);f0,f1=frame_of(sil),frame_of(edge)
rest=[(fill,PUR),(op,CR),(ld,LID),(inkm,INK),(gg,CR)]
svg([(sil,CR)]+rest,f0,'logo-dark.svg');svg([(edge,CR)]+rest,f1,'logo.svg')
im=wood();a=np.array(im).astype(float);sy=(a[...,3]/255)*(a[...,0]<150);svg([(sy,'#232629')],frame_of(sy),'symbolic.svg');svg([(np.maximum(sy,al(D)),CR),(sy,(66,22,100))],frame_of(sy),'woodcut.svg')
def outline(k=.040):
    d=cv2.GaussianBlur(sdm(al(D)).astype(np.float32),(0,0),9);x,y=EX-.05,EY-.01;e=np.hypot((ew[0]-x)/1.12,(ew[1]-y)/.98)-.262
    pu=np.maximum(circ(P0,x+.045,y+.13,.092),ll-P0[1]);return np.max(np.stack([al(np.abs(d+k*.4)-k),al(np.abs(e)-k*.8),al(np.maximum(np.abs(P0[1]-ll)-k*.8,e)),al(pu)]),0)
o=outline();svg([(o,'currentColor')],frame_of(o),'menu.svg')
q=os.path.join(OUT,'menu.svg');t=open(q).read().replace('<g ','<style id="current-color-scheme" type="text/css">.ColorScheme-Text{color:#ffffff;}</style><g ',1).replace('<path ','<path class="ColorScheme-Text" ');open(q,'w').write(t);open(os.path.join(OUT,'menu-dark.svg'),'w').write(t.replace('#ffffff','#232629'))
def airpic(closed):
    global opn,lid,pup,ll
    o=(opn,lid,pup,ll)
    if closed:opn,lid,pup,ll=eye+9,eye,eye+9,EY+.17-.55*(P0[0]-EX)**2
    r=air()
    if closed:r.alpha_composite(over(flat(al(np.maximum(np.abs(P0[1]-ll)-.020,eye-.0)),INK)))
    opn,lid,pup,ll=o;al_=np.array(r)[...,3]/255.;e=np.clip((.045-sdm(al_.astype(np.float32)))*S/2.2,0,1);z=over(flat(e,CR));z.alpha_composite(r);x,y,w_=frame_of(e);return z.crop((int(x),int(y),int(x+w_),int(y+w_))).resize((384,384),Image.LANCZOS)
airpic(False).save(os.path.join(OUT,'open.png'));airpic(True).save(os.path.join(OUT,'closed.png'))
def pixg(n,rim):
    m=n-(2 if rim else 0);x,y,w_=frame_of(al(D-.02));M=lambda a:cv2.warpAffine(a.astype(np.float32),np.float32([[m*8/w_,0,-x*m*8/w_],[0,m*8/w_,-y*m*8/w_]]),(m*8,m*8),flags=cv2.INTER_AREA)
    a=lambda d:cv2.resize(M(al(d)),(m,m),interpolation=cv2.INTER_AREA);v=cv2.resize(M(V),(m,m),interpolation=cv2.INTER_AREA);b=a(D)>.5;cr=np.array([[0,1,0],[1,1,1],[0,1,0]],np.uint8);dl=lambda z:cv2.dilate(z.astype(np.uint8),cr)>0
    g=np.zeros((m,m),int);by=np.tile(np.array([[0,2],[3,1]])/4.+.125,(m//2+1,m//2+1))[:m,:m];q=np.clip((v-.12)/.80*3.1,0,2.99);k=np.clip((q+by*(.9 if n>30 else .45)).astype(int),0,3);g[b]=k[b]+2
    e=a(eye)>.5;g[dl(e)&~e&b]=1;g[a(opn)>.5]=6;g[a(lid)>.45]=3;t=.026 if n>30 else .035;g[a(np.maximum(np.abs(P0[1]-ll)-t,eye))>.5]=1;g[a(pup)>.42]=1
    if n>30:g[a(bags-.008)>.5]=2;yy_,xx_=np.argwhere(a(gl-.012)>.3)[0];g[yy_,xx_]=6
    ot=np.zeros((n,n),int);p=(n-m)//2;ot[p:p+m,p:p+m]=g;in_=ot>0;ot[dl(in_)&~in_]=1
    if rim:z=ot>0;ot[dl(z)&~z]=7
    return ot
PAL=[None,INK,(80,28,122),(112,44,160),(160,92,208),(216,172,244),(255,255,255),CR]
def pimg(g,k):
    o=np.zeros(g.shape+(4,),np.uint8)
    for i,c in enumerate(PAL):
        if c:o[g==i]=tuple(c)+(255,)
    return Image.fromarray(np.kron(o,np.ones((k,k,1),np.uint8)).astype(np.uint8),'RGBA')
G={n:pixg(n,r) for n,r in((16,0),(22,0),(24,0),(32,0),(48,1))}
with open(os.path.join(OUT,'pixel.txt'),'w') as f:
    for n,g in G.items():f.write('%d\n'%n+''.join(''.join('.1234567'[v] for v in r)+'\n' for r in g))
for n,g in G.items():pimg(g,1).save(os.path.join(OUT,'px%d.png'%n))
for n in(16,22,24,32):pimg(G[n],2).save(os.path.join(OUT,'px%d@2.png'%n))

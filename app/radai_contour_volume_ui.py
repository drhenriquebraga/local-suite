"""Volume e máscaras do editor no navegador: os planos MPR são desenhados sem ida ao servidor."""

JS = r'''
(function(){'use strict';if(window.RadaiEditorVolume)return;
 // GUARDA: a grade é a de exibição do servidor (z superior, y posterior, x esquerdo).
 // Coronal e sagital saem com as linhas invertidas (flipud), como em Session.image().
 async function loadVolume(url,expected,progress,signal){
  var response=await fetch(url,{signal:signal});
  if(!response.ok)throw Error('VOLUME '+response.status);
  var info=JSON.parse(response.headers.get('X-Volume')||'{}'),shape=info.shape||[];
  if(shape.length!==3||(expected&&String(shape)!==String(expected)))throw Error('VOLUME_SHAPE');
  var total=shape[0]*shape[1]*shape[2]*2,buffer=new ArrayBuffer(total),view=new Uint8Array(buffer),got=0;
  var volume={data:new Int16Array(buffer),shape:shape,scale:info.scale,offset:info.offset,mono1:!!info.mono1,info:info};
  var reader=response.body.getReader();
  for(;;){
   var part=await reader.read();if(part.done)break;
   var chunk=part.value;if(got+chunk.length>total)throw Error('VOLUME_SIZE');
   view.set(chunk,got);got+=chunk.length;if(progress)progress(got/total,volume,Math.floor(got/(shape[1]*shape[2]*2)));
  }
  if(got!==total)throw Error('VOLUME_SIZE');
  return volume;
 }
 function parseBits(buffer){
  var bytes=new Uint8Array(buffer),n=new DataView(buffer).getUint32(0,true);
  var header=JSON.parse(new TextDecoder().decode(bytes.subarray(4,4+n)));
  if(header.box){var b=header.box;header.rb=Math.ceil(b[5]/8);header.bits=bytes.subarray(4+n);
   if(header.bits.length!==b[3]*b[4]*header.rb)throw Error('BITS_SIZE');}
  return header;
 }
 var lutCache={key:'',lut:null};
 function lut(vol,center,width){
  var key=[vol.scale,vol.offset,vol.mono1,center,width].join('|');if(lutCache.key===key)return lutCache.lut;
  var out=new Uint32Array(65536),k=255/width,base=center-width/2;
  for(var i=0;i<65536;i++){var v=(i-32768)*vol.scale+vol.offset,g=(v-base)*k;g=g<0?0:g>255?255:g|0;if(vol.mono1)g=255-g;out[i]=(0xFF000000|(g<<16)|(g<<8)|g)>>>0;}
  lutCache={key:key,lut:out};return out;
 }
 function render(vol,plane,index,center,width,target){
  var Z=vol.shape[0],Y=vol.shape[1],X=vol.shape[2],d=vol.data,L=lut(vol,center,width),w,h;
  if(plane==='axial'){w=X;h=Y}else if(plane==='coronal'){w=X;h=Z}else{w=Y;h=Z}
  if(target.width!==w||target.height!==h){target.width=w;target.height=h;target._image=null;}
  var ctx=target.getContext('2d');if(!target._image)target._image=ctx.createImageData(w,h);
  var img=target._image,px=new Uint32Array(img.data.buffer),YX=Y*X,i=0,r,c,base;
  if(plane==='axial'){base=index*YX;for(i=0;i<YX;i++)px[i]=L[d[base+i]+32768];}
  else if(plane==='coronal'){for(r=0;r<Z;r++){base=(Z-1-r)*YX+index*X;for(c=0;c<X;c++)px[i++]=L[d[base+c]+32768];}}
  else{for(r=0;r<Z;r++){base=(Z-1-r)*YX+index;for(c=0;c<Y;c++)px[i++]=L[d[base+c*X]+32768];}}
  ctx.putImageData(img,0,0);return target;
 }
 // Fatia da máscara empacotada: devolve a região ocupada no plano, ou null.
 function slice(entry,shape,plane,index){
  var b=entry.box,z0=b[0],y0=b[1],x0=b[2],bz=b[3],by=b[4],bx=b[5],rb=entry.rb,bits=entry.bits,Z=shape[0];
  if(!bz)return null;
  function bit(z,y,x){return (bits[(z*by+y)*rb+(x>>3)]>>(7-(x&7)))&1}
  var m,w,h,r0,c0,r,c;
  if(plane==='axial'){var k=index-z0;if(k<0||k>=bz)return null;w=bx;h=by;r0=y0;c0=x0;m=new Uint8Array(w*h);
   for(r=0;r<by;r++){var row=(k*by+r)*rb;for(c=0;c<bx;c++)m[r*bx+c]=(bits[row+(c>>3)]>>(7-(c&7)))&1;}}
  else if(plane==='coronal'){var j=index-y0;if(j<0||j>=by)return null;w=bx;h=bz;r0=Z-z0-bz;c0=x0;m=new Uint8Array(w*h);
   for(r=0;r<bz;r++)for(c=0;c<bx;c++)m[r*bx+c]=bit(bz-1-r,j,c);}
  else{var q=index-x0;if(q<0||q>=bx)return null;w=by;h=bz;r0=Z-z0-bz;c0=y0;m=new Uint8Array(w*h);
   for(r=0;r<bz;r++)for(c=0;c<by;c++)m[r*by+c]=bit(bz-1-r,c,q);}
  return {mask:m,w:w,h:h,r0:r0,c0:c0};
 }
 // Um bloco da máscara em bytes, x primeiro: a prévia de quem deforma trabalha nele.
 function block(entry,low,dim){
  var b=entry.box,out=new Uint8Array(dim[0]*dim[1]*dim[2]),x,y,z;if(!b[3])return out;
  var end=function(o,n,k){return Math.min(b[o]+b[n],low[k]+dim[k])};
  for(z=Math.max(b[0],low[2]);z<end(0,3,2);z++)for(y=Math.max(b[1],low[1]);y<end(1,4,1);y++){
   var row=((z-b[0])*b[4]+y-b[1])*entry.rb,base=((z-low[2])*dim[1]+y-low[1])*dim[0]-low[0];
   for(x=Math.max(b[2],low[0]);x<end(2,5,0);x++){var i=x-b[2];if((entry.bits[row+(i>>3)]>>(7-(i&7)))&1)out[base+x]=1;}
  }
  return out;
 }
 // Marching squares binário com pontos médios, como skimage.find_contours(nível 0,5)
 // sobre a máscara com borda zerada; regiões cheias não se ligam pela diagonal.
 var SEG=[[],[3,2],[2,1],[3,1],[0,1],[0,1,3,2],[0,2],[0,3],[3,0],[0,2],[3,0,2,1],[0,1],[3,1],[1,2],[3,2],[]];
 function contours(s,W,H){
  var m=s.mask,w=s.w,h=s.h,stride=2*w+5,adj=new Map(),i,j;
  function val(r,c){return r<0||c<0||r>=h||c>=w?0:m[r*w+c]}
  function key(r2,c2){return (r2+2)*stride+(c2+2)}
  function link(a,b){var x=adj.get(a);if(x)x.push(b);else adj.set(a,[b]);x=adj.get(b);if(x)x.push(a);else adj.set(b,[a]);}
  for(i=-1;i<h;i++){
   for(j=-1;j<w;j++){
    var code=val(i,j)*8+val(i,j+1)*4+val(i+1,j+1)*2+val(i+1,j);if(code===0||code===15)continue;
    var edges=SEG[code],e=[key(2*i,2*j+1),key(2*i+1,2*j+2),key(2*i+2,2*j+1),key(2*i+1,2*j)];
    for(var k=0;k<edges.length;k+=2)link(e[edges[k]],e[edges[k+1]]);
   }}
  var seen=new Set(),out=[];
  adj.forEach(function(_,start){
   if(seen.has(start))return;var poly=[],prev=-1,cur=start;
   while(!seen.has(cur)){seen.add(cur);var r2=Math.floor(cur/stride)-2,c2=cur%stride-2;
    poly.push([(s.c0+c2/2+.5)/W,(s.r0+r2/2+.5)/H]);var n=adj.get(cur);if(!n||n.length<2)break;var next=n[0]===prev?n[1]:n[0];prev=cur;cur=next;}
   if(poly.length>2)out.push(poly);
  });
  return out;
 }
 window.RadaiEditorVolume={loadVolume:loadVolume,parseBits:parseBits,render:render,slice:slice,block:block,contours:contours};
})();
'''

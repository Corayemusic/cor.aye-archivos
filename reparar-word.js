(()=>{'use strict';
// ---------- bytes ----------
const T=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?c>>>1^0xEDB88320:c>>>1;t[n]=c>>>0}return t})();
const crc=u=>{let c=-1;for(let i=0;i<u.length;i++)c=c>>>8^T[(c^u[i])&255];return ~c>>>0};
const u16=(b,o)=>b[o]|b[o+1]<<8,u32=(b,o)=>(b[o]|b[o+1]<<8|b[o+2]<<16|b[o+3]<<24)>>>0;
const ENC=new TextEncoder,TX=u=>new TextDecoder('utf-8').decode(u);
// Descompresor propio: si los datos se cortan o están pisados, devuelve lo que alcanzó a leer
const LB=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],LX=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0];
const DB=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],DX=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
const MAX=150e6;
function inflar(b,p){let out=new Uint8Array(65536),n=0,bit=0,nb=0,ok=false;
  const bits=k=>{while(nb<k){if(p>=b.length)throw 0;bit|=b[p++]<<nb;nb+=8}const v=bit&(1<<k)-1;bit>>>=k;nb-=k;return v};
  const arbol=(L)=>{const c=new Uint16Array(16),o=new Uint16Array(16),s=new Uint16Array(L.length);for(const l of L)c[l]++;c[0]=0;let q=1;for(let i=1;i<16;i++){q=q*2-c[i];if(q<0)throw 0;o[i]=o[i-1]+c[i-1]}for(let i=0;i<L.length;i++)if(L[i])s[o[L[i]]++]=i;return{c,s}};
  const sim=h=>{let code=0,first=0,idx=0;for(let l=1;l<16;l++){code|=bits(1);const c=h.c[l];if(code-c<first)return h.s[idx+code-first];idx+=c;first=first+c<<1;code<<=1}throw 0};
  const cabe=k=>{if(n+k>MAX)throw 0;if(n+k>out.length){const o=new Uint8Array(Math.max(out.length*2,n+k));o.set(out);out=o}};
  try{let fin;do{fin=bits(1);const t=bits(2);if(t==3)throw 0;
    if(t==0){bit=nb=0;if(p+4>b.length)throw 0;const l=u16(b,p);if((l^u16(b,p+2))!=65535)throw 0;p+=4;const m=Math.min(l,b.length-p);cabe(m);out.set(b.subarray(p,p+m),n);n+=m;p+=m;if(m<l)throw 0;continue}
    let H,D;if(t==1){const L=new Uint8Array(288);L.fill(8,0,144);L.fill(9,144,256);L.fill(7,256,280);L.fill(8,280);H=arbol(L);D=arbol(new Uint8Array(30).fill(5))}
    else{const a=bits(5)+257,d=bits(5)+1,c=bits(4)+4,O=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15],L=new Uint8Array(19);if(a>286||d>30)throw 0;for(let i=0;i<c;i++)L[O[i]]=bits(3);const h=arbol(L),R=new Uint8Array(a+d);let i=0;
      while(i<a+d){const s=sim(h);if(s<16)R[i++]=s;else{let v=0,r;if(s==16){if(!i)throw 0;v=R[i-1];r=3+bits(2)}else r=s==17?3+bits(3):11+bits(7);if(i+r>a+d)throw 0;while(r--)R[i++]=v}}
      if(!R[256])throw 0;H=arbol(R.subarray(0,a));D=arbol(R.subarray(a))}
    for(;;){const s=sim(H);if(s<256){cabe(1);out[n++]=s}else if(s==256)break;else{if(s>285)throw 0;const l=LB[s-257]+bits(LX[s-257]),q=sim(D);if(q>29)throw 0;const d=DB[q]+bits(DX[q]);if(d>n)throw 0;cabe(l);for(let i=0;i<l;i++,n++)out[n]=out[n-d]}}
  }while(!fin);ok=true}catch(e){if(e!==0&&!(e instanceof RangeError))throw e}
  return{d:out.slice(0,n),ok,fin:p-(nb>>3)}}
// ---------- partes del .docx: se buscan una por una, sin depender del índice ----------
function partes(b){const E=[],CD=new Map;
  for(let p=0;p+30<b.length;p++){if(b[p]!=80||b[p+1]!=75)continue;
    const cen=b[p+2]==1&&b[p+3]==2;if(!cen&&!(b[p+2]==3&&b[p+3]==4))continue;
    const h=p+(cen?10:8),nl=u16(b,p+(cen?28:26)),me=u16(b,h);if(!nl||nl>300||me!=0&&me!=8)continue;
    const ini=p+(cen?46:30);if(ini+nl>b.length)continue;const n=TX(b.subarray(ini,ini+nl)).replace(/\\/g,'/');if(/[\x00-\x1f\ufffd]/.test(n))continue;
    if(cen){CD.set(u32(b,p+42)+'|'+n,{crc:u32(b,p+16),cs:u32(b,p+20),us:u32(b,p+24)});continue}
    E.push({p,n,me,fl:u16(b,p+6),crc:u32(b,p+14),cs:u32(b,p+18),us:u32(b,p+22),dat:ini+nl+u16(b,p+28)})}
  let hasta=0;const R=[];
  for(const e of E){if(e.p<hasta||e.n.endsWith('/'))continue;let sabe=!(e.fl&8)||e.crc>0;const c=CD.get(e.p+'|'+e.n);if(!sabe&&c){Object.assign(e,c);sabe=true}
    if(e.dat>=b.length){continue}
    if(e.me==8){const r=inflar(b,e.dat);e.d=r.d;if(!sabe&&r.ok){const o=u32(b,r.fin)==0x08074b50?4:0;e.crc=u32(b,r.fin+o);e.us=r.d.length}e.ok=r.ok&&crc(r.d)==e.crc;if(e.ok)hasta=r.fin}
    else{e.d=b.slice(e.dat,sabe?e.dat+e.cs:e.dat);e.ok=sabe&&e.d.length==e.cs&&crc(e.d)==e.crc;if(e.ok)hasta=e.dat+e.cs}
    R.push(e)}
  // Un archivo pisado puede tener pedazos de dos documentos: no se mezclan
  const G=[];let g=null;for(const e of R){if(!g||g.has(e.n))G.push(g=new Map);g.set(e.n,e)}
  return G}
// ---------- XML ----------
const DOCX='word/document.xml';
const desesc=s=>s.replace(/&(#x?[0-9a-f]+|\w+);/gi,(m,x)=>{if(x[0]=='#'){const c=x[1]=='x'||x[1]=='X'?parseInt(x.slice(2),16):+x.slice(1);return c>31&&c<0x110000?String.fromCodePoint(c):' '}return({amp:'&',lt:'<',gt:'>',quot:'"',apos:"'"})[x]??m});
const limpio=s=>s.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd\ufffe\uffff]|[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]/g,'');
function texto(x){x=x.replace(/<mc:Fallback\b[\s\S]*?<\/mc:Fallback>/g,'');const P=[];let a='',m;const r=/<w:t(?:\s[^<>]*)?>([^<]*)|<w:(tab|br|cr)(?:\s[^<>]*)?\/>|<\/w:(p|tc)>/g;
  while(m=r.exec(x)){if(m[1]!=null)a+=desesc(m[1]);else if(m[2])a+=m[2]=='tab'?'\t':'\n';else if(m[3]=='p'){P.push(a);a=''}}if(a)P.push(a);return P.map(limpio)}
// Corta el XML en el último párrafo sano y cierra lo que quedó abierto
function cerrar(x){const r=/<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<(\/?)([A-Za-z_][\w:.-]*)((?:\s+[\w:.-]+\s*=\s*(?:"[^"<]*"|'[^'<]*'))*)\s*(\/?)>/g;
  const S=[];let m,u=0,pos=0,pil=[];
  while(m=r.exec(x)){const en=x.slice(u,m.index);if(/[<\ufffd\x00-\x08\x0b\x0c\x0e-\x1f]/.test(en)||/&(?!(#\d+|#x[\da-f]+|amp|lt|gt|quot|apos);)/i.test(en))break;u=r.lastIndex;if(!m[2])continue;
    if(/[\ufffd\x00-\x08]/.test(m[3]))break;
    if(m[1]){if(S.pop()!=m[2])break;if(!S.length){return{x:x.slice(0,u),ent:true}}if((m[2]=='w:p'||m[2]=='w:tbl')&&!S.includes('w:p')){pos=u;pil=S.slice()}}else if(!m[4])S.push(m[2])}
  return pos?{x:x.slice(0,pos)+pil.reverse().map(t=>`</${t}>`).join(''),ent:false,pos}:null}
const xml=s=>{const d=new DOMParser().parseFromString(s,'application/xml');return d.getElementsByTagName('parsererror').length?null:d};
const ser=d=>'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'+new XMLSerializer().serializeToString(d.documentElement);
const NR='http://schemas.openxmlformats.org/officeDocument/2006/relationships',NP='http://schemas.openxmlformats.org/package/2006/',WM='application/vnd.openxmlformats-officedocument.wordprocessingml.';
const TIPO=n=>{let m;if(n==DOCX)return WM+'document.main+xml';if(m=n.match(/^word\/(styles|settings|fontTable|webSettings|numbering|footnotes|endnotes|comments)\.xml$/))return WM+m[1]+'+xml';if(/^word\/theme\/theme\d+\.xml$/.test(n))return'application/vnd.openxmlformats-officedocument.theme+xml';return null};
const MEDIA={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',bmp:'image/bmp',tif:'image/tiff',tiff:'image/tiff',emf:'image/x-emf',wmf:'image/x-wmf',svg:'image/svg+xml'};
const relDe=n=>n.replace(/([^/]+)$/,'_rels/$1.rels');
const resol=(n,t)=>{if(t[0]=='/')return t.slice(1);const a=n.split('/').slice(0,-1);for(const s of t.split('/'))s=='..'?a.pop():s!='.'&&a.push(s);return a.join('/')};
// Saca las referencias a partes que se perdieron (si quedan, Word dice que el archivo está dañado)
function sinSueltos(d,ids,hay){const q=t=>[...d.getElementsByTagName(t)],fuera=e=>{let x=e;for(let p=e;p=p.parentElement;)if(p.nodeName=='mc:AlternateContent')x=p;x.remove()};
  const falta=e=>[...e.attributes].some(a=>a.namespaceURI==NR&&a.value&&!ids.has(a.value));
  for(const t of['w:headerReference','w:footerReference','w:altChunk','w:subDoc','w:control'])q(t).forEach(e=>falta(e)&&e.remove());
  for(const t of['w:drawing','w:pict','w:object'])q(t).forEach(e=>{if(e.isConnected&&[e,...e.getElementsByTagName('*')].some(falta))fuera(e)});
  q('w:hyperlink').forEach(e=>falta(e)&&e.removeAttributeNS(NR,'id'));
  for(const[p,T]of[['footnotes',['w:footnoteReference']],['endnotes',['w:endnoteReference']],['comments',['w:commentReference','w:commentRangeStart','w:commentRangeEnd']]])if(!hay.has(`word/${p}.xml`))T.forEach(t=>q(t).forEach(e=>e.remove()));
  // una celda de tabla sin párrafo también es un error para Word
  q('w:tc').forEach(c=>{if(c.lastElementChild?.nodeName!='w:p')c.append(d.createElementNS(c.namespaceURI,'w:p'))});
  [...d.getElementsByTagName('*')].forEach(e=>falta(e)&&[...e.attributes].forEach(a=>a.namespaceURI==NR&&!ids.has(a.value)&&e.removeAttributeNode(a)))}
function conFormato(g,docXml){const hay=new Map;for(const[n,e]of g)if(e.ok)hay.set(n,e.d);hay.set(DOCX,docXml);
  const orig=hay.has('[Content_Types].xml')?xml(TX(hay.get('[Content_Types].xml'))):null,rd=hay.has(relDe(DOCX))?xml(TX(hay.get(relDe(DOCX)))):null;
  for(const n of['[Content_Types].xml','_rels/.rels',relDe(DOCX)])hay.delete(n);
  const def=new Map([['rels','application/vnd.openxmlformats-package.relationships+xml'],['xml','application/xml']]),ov=new Map;
  for(const k in MEDIA)def.set(k,MEDIA[k]);
  if(orig){for(const e of orig.getElementsByTagName('Default'))def.set((e.getAttribute('Extension')||'').toLowerCase(),e.getAttribute('ContentType'));for(const e of orig.getElementsByTagName('Override'))ov.set((e.getAttribute('PartName')||'').slice(1),e.getAttribute('ContentType'))}
  for(const n of[...hay.keys()]){if(n.endsWith('.rels'))continue;const x=n.split('.').pop().toLowerCase();if(!ov.has(n)){const t=TIPO(n);if(t)ov.set(n,t);else if(x=='xml'||!def.has(x))hay.delete(n)}}
  // Partes con enlaces propios: si les falta algo se descartan
  let cambio=true;while(cambio){cambio=false;for(const n of[...hay.keys()]){if(n==DOCX||n.endsWith('.rels')||!n.endsWith('.xml'))continue;const s=TX(hay.get(n)),ids=[...s.matchAll(/\sr:(?:id|embed|link|pict)="([^"]+)"/g)].map(m=>m[1]);if(!ids.length)continue;
    const r=hay.has(relDe(n))?xml(TX(hay.get(relDe(n)))):null,bien=new Set;if(r)for(const e of r.getElementsByTagName('Relationship'))if(e.getAttribute('TargetMode')=='External'||hay.has(resol(n,e.getAttribute('Target'))))bien.add(e.getAttribute('Id'));
    if(ids.some(i=>!bien.has(i))){hay.delete(n);hay.delete(relDe(n));cambio=true}}}
  for(const n of[...hay.keys()])if(n.endsWith('.rels')){const r=xml(TX(hay.get(n))),de=n.replace('_rels/','').replace(/\.rels$/,'');if(!r||!hay.has(de)){hay.delete(n);continue}for(const e of[...r.getElementsByTagName('Relationship')])if(e.getAttribute('TargetMode')!='External'&&!hay.has(resol(de,e.getAttribute('Target'))))e.remove();hay.set(n,ENC.encode(ser(r)))}
  const ids=new Set,rel=[];const esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
  if(rd)for(const e of rd.getElementsByTagName('Relationship')){const ex=e.getAttribute('TargetMode')=='External';if(ex||hay.has(resol(DOCX,e.getAttribute('Target')))){ids.add(e.getAttribute('Id'));rel.push(`<Relationship Id="${esc(e.getAttribute('Id'))}" Type="${esc(e.getAttribute('Type'))}" Target="${esc(e.getAttribute('Target'))}"${ex?' TargetMode="External"':''}/>`)}}
  else for(const n of hay.keys()){const m=n.match(/^word\/(?:(styles|settings|fontTable|webSettings|numbering|footnotes|endnotes|comments)|theme\/(theme)\d+)\.xml$/);if(m)rel.push(`<Relationship Id="cor${rel.length+1}" Type="${NR}/${m[1]||m[2]}" Target="${n.slice(5)}"/>`)}
  const d=xml(TX(docXml));if(!d)return null;sinSueltos(d,ids,hay);const bo=d.getElementsByTagName('w:body')[0];if(bo&&bo.lastElementChild?.nodeName!='w:sectPr'){const W=bo.namespaceURI,s=d.createElementNS(W,'w:sectPr');for(const[t,o]of[['w:pgSz',{w:11906,h:16838}],['w:pgMar',{top:1440,right:1440,bottom:1440,left:1440,header:708,footer:708,gutter:0}]]){const e=d.createElementNS(W,t);for(const k in o)e.setAttributeNS(W,'w:'+k,o[k]);s.append(e)}bo.append(s)}
  hay.set(DOCX,ENC.encode(ser(d)));
  const cab='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',R=`<Relationships xmlns="${NP}relationships">`;
  const pr=[['officeDocument',DOCX]];const O=[];
  O.push(['[Content_Types].xml',cab+`<Types xmlns="${NP}content-types">`+[...def].map(([k,v])=>`<Default Extension="${esc(k)}" ContentType="${esc(v)}"/>`).join('')+[...ov].filter(([n])=>hay.has(n)).map(([k,v])=>`<Override PartName="/${esc(k)}" ContentType="${esc(v)}"/>`).join('')+'</Types>']);
  O.push(['_rels/.rels',cab+R+pr.map(([t,n],i)=>`<Relationship Id="rId${i+1}" Type="${NR}/${t}" Target="${n}"/>`).join('')+(hay.has('docProps/core.xml')?`<Relationship Id="rId2" Type="${NP}relationships/metadata/core-properties" Target="docProps/core.xml"/>`:'')+'</Relationships>']);
  O.push([relDe(DOCX),cab+R+rel.join('')+'</Relationships>']);
  return zip([...O.map(([n,s])=>[n,ENC.encode(s)]),...hay])}
function soloTexto(P){const e=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'),W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';
  const c=P.map(p=>'<w:p><w:r>'+p.split(/([\t\n])/).map(s=>s=='\t'?'<w:tab/>':s=='\n'?'<w:br/>':s?`<w:t xml:space="preserve">${e(s)}</w:t>`:'').join('')+'</w:r></w:p>').join('');
  const cab='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
  return zip([['[Content_Types].xml',cab+`<Types xmlns="${NP}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/${DOCX}" ContentType="${WM}document.main+xml"/></Types>`],['_rels/.rels',cab+`<Relationships xmlns="${NP}relationships"><Relationship Id="rId1" Type="${NR}/officeDocument" Target="${DOCX}"/></Relationships>`],[DOCX,cab+`<w:document xmlns:w="${W}"><w:body>${c}<w:sectPr/></w:body></w:document>`]].map(([n,s])=>[n,ENC.encode(s)]))}
function zip(F){const P=[],C=[];let o=0,cn=0;const w=(...v)=>{const b=new Uint8Array(v.reduce((s,x)=>s+x[1],0)),d=new DataView(b.buffer);let q=0;for(const[x,n]of v){n==2?d.setUint16(q,x,true):d.setUint32(q,x,true);q+=n}return b};
  for(const[n,u]of F){const f=ENC.encode(n),c=[[20,2],[2048,2],[0,2],[0,2],[0x5C21,2],[crc(u),4],[u.length,4],[u.length,4],[f.length,2],[0,2]];P.push(w([0x04034b50,4],...c),f,u);const r=w([0x02014b50,4],[20,2],...c,[0,2],[0,2],[0,2],[0,4],[o,4]);C.push(r,f);cn+=r.length+f.length;o+=30+f.length+u.length}
  const A=[...P,...C,w([0x06054b50,4],[0,2],[0,2],[F.length,2],[F.length,2],[cn,4],[o,4],[0,2])],R=new Uint8Array(A.reduce((s,x)=>s+x.length,0));let q=0;for(const x of A){R.set(x,q);q+=x.length}return R}
// ---------- .doc viejo: se busca el texto guardado adentro ----------
const W52={0x85:'…',0x91:'‘',0x92:'’',0x93:'“',0x94:'”',0x95:'•',0x96:'–',0x97:'—'},ALTO=new Set([0x18,0x19,0x1c,0x1d,0x13,0x14,0x26,0x22]);
const letra=c=>c>=0x20&&c<0x7f||c==9||c==13||c==11||c==12||c==7||c>=0x13&&c<=0x15||c==0xa0||c==0xa1||c==0xaa||c==0xab||c==0xb0||c==0xba||c==0xbb||c>=0xbf;
function textoDoc(b){const R=[];const ver=(s,p)=>{const L=(s.match(/[a-záéíóúüñ]/gi)||[]).length,E=(s.match(/ /g)||[]).length;
    if(s.length<25||L/s.length<.6||E/s.length<.07||E/s.length>.35||/<\?xml|xmlns|Times New Roman|Normal\.dot|Microsoft (Office )?Word|Fuente de p|Default Paragraph/i.test(s))return;R.push([p,s])};
  let s='',i0=0;for(let i=0;i<=b.length;i++){const c=b[i];if(i<b.length&&(letra(c)||W52[c])){if(!s)i0=i;s+=W52[c]||String.fromCharCode(c)}else if(s){ver(s,i0);s=''}}
  for(const o of[0,1]){s='';for(let i=o;i<=b.length+1;i+=2){const c=b[i],h=b[i+1];if(i+1<b.length&&(h==0&&letra(c)||h==0x20&&ALTO.has(c))){if(!s)i0=i;s+=String.fromCharCode(c|h<<8)}else if(s){ver(s,i0);s=''}}}
  return R.sort((a,b)=>a[0]-b[0]).flatMap(([,s])=>s.replace(/\x13[^\x14\x15]*\x14?/g,'').replace(/\x15/g,'').replace(/\x07/g,'\t').replace(/\x0b/g,'\n').split(/[\r\x0c]/)).map(limpio)}
// ---------- diagnóstico ----------
const OTRO=[['ffd8ff','una foto JPG'],['89504e47','una imagen PNG'],['25504446','un PDF'],['47494638','un GIF'],['52494646','un audio o video'],['494433','un MP3'],['4d5a','un programa']];
function reparar(nombre,b){const base=nombre.replace(/\.[^.]*$/,''),R={nombre,sal:[],est:'',ver:''};
  if(nombre.startsWith('~$'))return{...R,est:'No es un documento: es un archivo temporal de Word. Se puede ignorar.'};
  if(!b.length)return{...R,est:'Está vacío. No hay nada que rescatar.'};
  let mejor=null;for(const g of partes(b)){const e=g.get(DOCX);const P=e?texto(TX(e.d)):[],l=P.join('').trim().length;if(!mejor||l>mejor.l)mejor={g,e,P,l}}
  const media=mejor?[...mejor.g.values()].filter(e=>e.ok&&/^word\/media\//.test(e.n)):[];
  if(mejor&&(mejor.l||mejor.e?.ok)){const{g,e}=mejor,todas=[...g.values()].every(x=>x.ok),x=TX(e.d),c=e.ok?{x,ent:true}:cerrar(x);let P=mejor.P,pct=0;
    if(!e.ok){const sano=c?.pos??(c?x.length:0),A=c?texto(x.slice(0,sano)):[],D=texto(x.slice(sano)).filter(t=>t.trim());P=D.length?[...A,'[Desde acá el texto puede estar dañado o mezclado]',...D]:A;if(e.us)pct=Math.min(99,Math.max(1,Math.round(ENC.encode(x.slice(0,sano)).length/e.us*100)))}
    R.ver=P.join(' ');
    let f=null;try{f=c&&conFormato(g,ENC.encode(c.x))}catch(err){console.error(err)}
    if(f)R.sal.push(['Con formato',`${base} (reparado).docx`,f]);if(mejor.l)R.sal.push(['Solo texto',`${base} (solo texto).docx`,soloTexto(P)]);
    if(e.ok)R.est=todas&&g.has('[Content_Types].xml')?'Reparado: el contenido está completo.':'Se rescató todo el texto. Puede faltar alguna imagen o parte del formato.';
    else R.est=`Rescatado en parte${pct?`: cerca del ${pct}% del documento está sano`:''}. Revisalo, sobre todo al final.`;
    return R}
  const ole=b[0]==0xd0&&b[1]==0xcf||/\.(doc|dot)$/i.test(nombre);
  if(ole){const P=textoDoc(b);if(P.join('').trim().length>24){R.ver=P.join(' ');R.sal.push(['Solo texto',`${base} (solo texto).docx`,soloTexto(P)]);R.est='Se rescató el texto que quedaba, sin formato. Puede haber partes mezcladas o de otro documento.';return R}}
  if(media.length){R.sal.push(['Imágenes',`${base} (imagenes).zip`,zip(media.map(m=>[m.n.slice(11),m.d]))]);R.est='El texto se perdió, pero se rescataron imágenes del documento.';return R}
  let z=0;for(let i=0;i<b.length;i++)if(!b[i])z++;const h=[...b.subarray(0,4)].map(x=>x.toString(16).padStart(2,'0')).join(''),o=OTRO.find(x=>h.startsWith(x[0]));
  R.est=z==b.length?'Está todo en cero: el contenido ya no existe. No se puede reparar.':o?`Fue pisado por ${o[1]}. El documento ya no está ahí.`:'No quedó texto que se pueda leer. No se puede reparar.';return R}
// ---------- pantalla ----------
const $=i=>document.getElementById(i);let OK=[],trabajando=false;
const bajar=(n,u)=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([u]));a.download=n;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000)};
const el=(t,c,s)=>{const e=document.createElement(t);if(c)e.className=c;if(s!=null)e.textContent=s;return e};
async function procesar(F){if(trabajando)return;const W=F.filter(f=>/\.(docx?|docm|dotx?)$/i.test(f.name));if(!W.length){$('estado').textContent='No hay archivos de Word (.docx o .doc) en lo que elegiste.';return}
  trabajando=true;OK=[];$('lista').replaceChildren();$('todo').hidden=true;$('ba').disabled=$('bc').disabled=true;let bien=0,i=0;
  for(const f of W){$('estado').textContent=`Revisando ${++i} de ${W.length}…`;await new Promise(r=>setTimeout(r));let r;
    try{r=f.size>300e6?{nombre:f.name,sal:[],est:'Es demasiado grande para revisarlo acá.'}:reparar(f.name,new Uint8Array(await f.arrayBuffer()))}catch(e){console.error(e);r={nombre:f.name,sal:[],est:'No se pudo leer este archivo.'}}
    const li=el('li');li.append(el('p','n',r.nombre),el('p','e',r.est));if(r.ver?.trim())li.append(el('p','v','“'+r.ver.replace(/\s+/g,' ').trim().slice(0,160)+'…”'));
    if(r.sal.length){bien++;const d=el('div','b');for(const[t,n,u]of r.sal){OK.push([(t=='Imágenes'?'Imagenes':t)+'/'+n,u]);const b=el('button','s c','Descargar: '+t.toLowerCase());b.type='button';b.onclick=()=>bajar(n,u);d.append(b)}li.append(d);const u=[...$('lista').children].find(x=>!x.dataset.ok);li.dataset.ok=1;$('lista').insertBefore(li,u||null)}else $('lista').append(li)}
  $('estado').textContent=`Listo: se rescató algo de ${bien} de ${W.length} ${W.length==1?'archivo':'archivos'}.`;$('todo').hidden=!bien;$('ba').disabled=$('bc').disabled=false;trabajando=false}
$('todo').onclick=()=>{const v=new Set;bajar('Word rescatados.zip',zip(OK.map(([n,u])=>{let m=n,i=2;while(v.has(m.toLowerCase()))m=n.replace(/(\.[^.]+)$/,` ${i++}$1`);v.add(m.toLowerCase());return[m,u]})))};
$('ba').onclick=()=>$('fa').click();$('bc').onclick=()=>$('fc').click();
for(const i of['fa','fc'])$(i).onchange=e=>{const F=[...e.target.files];e.target.value='';if(F.length)procesar(F)};
const leer=async e=>{if(e.isFile)return[await new Promise((s,n)=>e.file(s,n))];const r=e.createReader(),R=[];for(;;){const l=await new Promise((s,n)=>r.readEntries(s,n));if(!l.length)break;for(const x of l)R.push(...await leer(x))}return R};
addEventListener('dragover',e=>{e.preventDefault();$('zona').classList.add('on')});addEventListener('dragleave',e=>{if(!e.relatedTarget)$('zona').classList.remove('on')});
addEventListener('drop',async e=>{e.preventDefault();$('zona').classList.remove('on');const E=[...e.dataTransfer.items].map(i=>i.webkitGetAsEntry?.()).filter(Boolean);try{const F=[];for(const x of E)F.push(...await leer(x));procesar(F)}catch{$('estado').textContent='No se pudieron leer. Probá con los botones.'}});
})();

function gunzip64(s){
const abc="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/", b=[];let v=0,n=0;for(const c of s){let k=abc.indexOf(c);if(k<0)continue;v=(v<<6)|k;n+=6;if(n>=8){n-=8;b.push((v>>n)&255)}}
if(b[0]!==31||b[1]!==139||b[3]!==0)throw Error("unsupported gzip header");
let p=80,o=[];function bits(n){let x=0;for(let i=0;i<n;i++,p++)x|=((b[p>>3]>>(p&7))&1)<<i;return x}
function tree(l){let count=Array(16).fill(0),next=Array(16).fill(0),m=new Map();for(let x of l)if(x)count[x]++;for(let i=1;i<16;i++)next[i]=(next[i-1]+count[i-1])*2;for(let i=0;i<l.length;i++)if(l[i])m.set((1<<l[i])|next[l[i]]++,i);return m}
function sym(t){let x=1;for(let i=0;i<15;i++){x=x*2+bits(1);if(t.has(x))return t.get(x)}throw Error("bad huffman")}
const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577];
let last;do{last=bits(1);let type=bits(2),l,d;if(type===0){p=(p+7)&~7;let k=bits(16);if((k^bits(16))!==65535)throw Error("stored length");while(k--)o.push(bits(8));continue}
if(type===1){l=tree(Array.from({length:288},(_,i)=>i<144?8:i<256?9:i<280?7:8));d=tree(Array(32).fill(5))}
else if(type===2){let nl=bits(5)+257,nd=bits(5)+1,nc=bits(4)+4,cl=Array(19).fill(0),order=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];for(let i=0;i<nc;i++)cl[order[i]]=bits(3);let ct=tree(cl),a=[];while(a.length<nl+nd){let x=sym(ct);if(x<16)a.push(x);else{let k=x===16?bits(2)+3:x===17?bits(3)+3:bits(7)+11;let y=x===16?a[a.length-1]:0;while(k--)a.push(y)}}l=tree(a.slice(0,nl));d=tree(a.slice(nl))}
else throw Error("block type");while(true){let x=sym(l);if(x<256)o.push(x);else if(x===256)break;else{let j=x-257,k=lb[j]+bits(j<8||j===28?0:Math.floor(j/4)-1),z=sym(d),dist=db[z]+bits(z<4?0:Math.floor(z/2)-1);if(dist>o.length)throw Error("distance");while(k--)o.push(o[o.length-dist])}}}while(!last);
let crc=0xffffffff;for(let x of o){crc^=x;for(let j=0;j<8;j++)crc=(crc>>>1)^((crc&1)?0xedb88320:0)}const u=i=>(b[i]|b[i+1]<<8|b[i+2]<<16|b[i+3]<<24)>>>0;if(((crc^0xffffffff)>>>0)!==u(b.length-8)||o.length!==u(b.length-4))throw Error("gzip integrity");let out="";for(let i=0;i<o.length;i+=8192)out+=String.fromCharCode(...o.slice(i,i+8192));return out
}
module.exports=gunzip64;
if(require.main===module){const fs=require('fs');const raw=gunzip64(fs.readFileSync(process.argv[2]).toString('base64'));JSON.parse(raw);console.log(raw.length);}

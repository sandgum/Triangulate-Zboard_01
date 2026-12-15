'use strict';
const z=require('node:zlib');
for (const key of ['fs.read','fs.write','net','child','worker','addons','ffi','wasi']) {
  if(process.permission.has(key)!==false)throw Error('permission');
}
function check(x){if(!x)throw Error('format');}
async function main(){
  const parts=[];let length=0;
  for await(const x of process.stdin){length+=x.length;check(length<26000000);parts.push(x)}
  const input=Buffer.concat(parts),sig=Buffer.from([80,75,3,4]);
  let n=0;
  for(let i=0;i>=0&&i+30<input.length;i=input.indexOf(sig,i+4)){
    const u=k=>input.readUInt16LE(i+k),name=input.subarray(i+30,i+30+u(26)).toString('utf8');
    if(!/^FULL\/female9\/[a-z0-9_/]+\/f9_[a-z0-9_]+\.wav$/i.test(name))continue;
    if(name.includes('fry')||name.includes('spoken'))continue;
    check(u(8)===8&&u(6)===8&&n++<32);
    const start=i+30+u(26)+u(28),end=input.indexOf(sig,start);
    if(end<0)break;
    const raw=input.subarray(start,end);
    const {buffer:w,engine}=z.inflateRawSync(raw,{info:true,maxOutputLength:12000000});
    const pos=start+engine.bytesWritten;
    check(input.readUInt32LE(pos)===0x08074b50&&input.readUInt32LE(pos+4)===z.crc32(w)&&input.readUInt32LE(pos+8)===engine.bytesWritten&&input.readUInt32LE(pos+12)===w.length);
    check(w.toString('ascii',0,4)==='RIFF'&&w.toString('ascii',8,12)==='WAVE');
    let fmt=0,rate=0,bits=0,nch=0;
    for(let j=12;j+8<=w.length;){
      const k=w.toString('ascii',j,j+4),size=w.readUInt32LE(j+4);j+=8;check(j+size<=w.length);
      if(k==='fmt '){fmt=w.readUInt16LE(j);nch=w.readUInt16LE(j+2);rate=w.readUInt32LE(j+4);bits=w.readUInt16LE(j+14)}
      if(k==='data'){
        check(fmt===1&&[16,24,32].includes(bits)&&nch===1&&[44100,48000].includes(rate)&&size%(bits/8)===0);
        const count=size/(bits/8),out=Buffer.alloc(4*count);
        for(let a=0;a<count;a++)out.writeFloatLE(w.readIntLE(j+a*bits/8,bits/8)/2**(bits-1),a*4);
        process.stdout.write(name.split('/').pop()+' '+rate+' '+count+'\n');process.stdout.write(out);break;
      }
      j+=size+(size&1);
    }
  }
}
main().catch(e=>{console.error(e.message);process.exitCode=1});

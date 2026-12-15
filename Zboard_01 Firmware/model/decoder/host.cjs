// Invoked via node --permission -e. No script path or file access is granted.
'use strict';
function check(ok) { if (!ok) throw new Error('Decoder isolation check failed'); }
check(process.permission && process.env.NODE_OPTIONS === undefined);
for (const key of ['fs.read','fs.write','net','child','worker','addons','ffi','wasi']) {
  check(process.permission.has(key) === false);
}
async function run() {
  const chunks = [];
  let bytes = 0;
  for await (const chunk of process.stdin) {
    bytes += chunk.length;
    check(bytes <= 17*1024*1024);
    chunks.push(chunk);
  }
  const data = Buffer.concat(chunks);
  const size = data.readUInt32LE(0);
  check(size > 0 && size < 1024*1024 && size+4 < data.length);
  const module = new WebAssembly.Module(data.subarray(4,4+size));
  check(WebAssembly.Module.imports(module).length === 0);
  const api = new WebAssembly.Instance(module, Object.create(null)).exports;
  check(api.memory.buffer.byteLength === 32*1024*1024);
  const payload = data.subarray(4+size);
  check(payload.length <= 16*1024*1024);
  const input = api.input_ptr();
  const output = api.output_ptr();
  new Uint8Array(api.memory.buffer,input,payload.length).set(payload);
  const result = api.decode(payload.length);
  if (!result) { process.exitCode=2; return; }
  const rate = result >>> 1, channels = (result & 1)+1;
  check([22050,32000,44100,48000].includes(rate));
  const header = Buffer.alloc(8);
  header.writeUInt32LE(rate);
  header.writeUInt32LE(channels,4);
  process.stdout.write(header);
  process.stdout.write(Buffer.from(api.memory.buffer,output,60*rate*channels*2));
}
run().catch(e=>{process.exitCode=e instanceof WebAssembly.RuntimeError ? 2 : 3;});

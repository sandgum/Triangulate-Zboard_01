// Node 26, local Espressif WebAssembly package. No radio passthrough or external relay.
import fs from 'node:fs';
import {initSync,WasmEmulator} from './esp-emu-1.5.0-wasm/www/pkg/esp_emu.js';
const [build,app,limit='60',size='16']=process.argv.slice(2);
const wasm=fs.readFileSync('esp-emu-1.5.0-wasm/www/pkg/esp_emu_bg.wasm');
initSync({module:wasm});
const flash=Buffer.alloc(16*1024*1024,255);
const args=JSON.parse(fs.readFileSync(build+'/flasher_args.json'));
for(const [addr,path] of Object.entries(args.flash_files)){
 const bytes=fs.readFileSync(path===args.app.file?app:build+'/'+path);
 flash.set(bytes,Number(addr));
 console.log(addr,path,bytes.length);
}
const chip=new WasmEmulator('esp32s31');
chip.load_default_rom();
chip.set_boot_from_rom(true);
chip.set_psram_size(Number(size)*1024*1024);
chip.load_firmware(flash);
for(const pin of [2,46,55,56,21])chip.gpio_set_input(pin,true);
const start=Date.now();
console.log('CONFIG',chip.num_harts(),chip.psram_size(),chip.cycles_per_us());
let text='', i=0;
for(;Date.now()-start<1000*Number(limit);i++){
 const out=chip.run_batch(250000);
 if(out){ process.stdout.write(out);text=(text+out).slice(-5000); }
 if(chip.faulted()){console.log('FAULT',chip.fault_report());break}
 if(chip.needs_restart()){console.log('RESTART');break}
 if(text.includes('ZBENCH_DONE'))break;
}
console.log('\nRESULT',JSON.stringify({ms:Date.now()-start,cycles:chip.cycles(),emulatedUs:chip.emulated_us(),mhz:chip.cycles_per_us(),psram:chip.psram_size(),harts:chip.num_harts(),pcs:[0,1].map(i=>chip.hart_pc(i).toString(16)),batches:i}));
chip.free();

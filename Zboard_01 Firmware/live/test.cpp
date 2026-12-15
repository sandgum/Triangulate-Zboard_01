#include "audio.hpp"
#include <thread>
int main(){ setbuf(stdout,NULL); puts("start");
    CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    try{
        Devices d; puts("enum");
        printf("Default: %ls / %ls / %ls\n",current().name.c_str(),current(eMultimedia).name.c_str(),current(eCommunications).name.c_str());
        printf("Capture: %ls\n",d.cable.name.c_str());
        for(auto& e:d.outs) printf("Physical: %ls\n",e.name.c_str());
        if(d.outs.empty() || d.cable.id.empty()) return 1;
        Status s;
        s.volume=0;
        s.karaoke=true;
        std::thread t(worker,std::ref(s),d.cable.id,d.outs[0].id);
        for(int i=0;i<100&&!s.ready&&!s.error;++i) Sleep(20);
        if(!s.ready){s.stop=true;t.join();throw s.error.load();}
        try{
            puts("stream"); auto signal=client(d.cable.id);
            WAVEFORMATEX fmt={WAVE_FORMAT_PCM,2,48000,192000,4,16,0};
            check(signal->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,2000000,0,&fmt,nullptr));
            ComPtr<IAudioRenderClient> out;check(signal->GetService(IID_PPV_ARGS(&out)));
            check(signal->Start());
            int peak=0;
            for(int i=0;i<400;++i){
                UINT32 pad; check(signal->GetCurrentPadding(&pad));
                if(pad<2400){
                    BYTE *b;check(out->GetBuffer(960,&b));
                    for(int k=0;k<960;++k) ((short*)b)[k*2]=((short*)b)[k*2+1]=(short)(4500*sin(k*6.2831853/120));
                    check(out->ReleaseBuffer(960,0));
                }
                if(i==170) s.karaoke=false;
                peak=std::max(peak,s.level.load()); Sleep(10);
            }
            signal->Stop();
            printf("peak %d/1000, rate %d, glitches %d, max pump %d us, hr %08x\n",peak,s.rate.load(),s.drops.load(),s.peakUs.load(),s.error.load());
        }catch(...){s.stop=true;t.join();throw;}
        s.stop=true;t.join();
        return s.error?1:0;
    }catch(HRESULT h){printf("test failed %08x\n",h);return 2;}
}


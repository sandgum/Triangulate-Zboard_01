#pragma once
#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <functiondiscoverykeys_devpkey.h>
#include <audioclient.h>
#include <avrt.h>
#include <mmreg.h>
#include <wrl.h>
#include <vector>
#include <atomic>
#include <algorithm>
#include <memory>
#include <string>
#include <cmath>
#include <cstdio>
extern "C" {
#include "separator.h"
}
using namespace Microsoft::WRL;
using std::wstring;
using std::vector;
inline void check(HRESULT hr) { if(FAILED(hr)) throw hr; }
using Device=ComPtr<IMMDevice>;
struct Endpoint { wstring id,name; };
ComPtr<IMMDeviceEnumerator> enumerator(){
    ComPtr<IMMDeviceEnumerator> e;
    check(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_ALL,IID_PPV_ARGS(&e)));
    return e;
}
Device lookup(const wstring& id){
    Device d; check(enumerator()->GetDevice(id.c_str(),&d)); return d;
}
Endpoint info(Device d){
    LPWSTR id=nullptr; check(d->GetId(&id));
    Endpoint a{id,L""}; CoTaskMemFree(id);
    ComPtr<IPropertyStore> store;
    check(d->OpenPropertyStore(STGM_READ,&store));
    PROPVARIANT value={}; check(store->GetValue(PKEY_Device_FriendlyName,&value));
    if(value.vt==VT_LPWSTR) a.name=value.pwszVal;
    PropVariantClear(&value);
    return a;
}
Endpoint current(ERole role=eConsole){
    Device d; check(enumerator()->GetDefaultAudioEndpoint(eRender,role,&d)); return info(d);
}
struct Devices{
    Endpoint cable;
    vector<Endpoint> outs;
    Devices(){
        ComPtr<IMMDeviceCollection> list;
        check(enumerator()->EnumAudioEndpoints(eRender,DEVICE_STATE_ACTIVE,&list));
        UINT n; check(list->GetCount(&n));
        for(UINT i=0;i<n;++i){
            Device d; check(list->Item(i,&d));
            auto ep=info(d);
            if(ep.name.find(L"VB-Audio Virtual Cable")!=wstring::npos){
                if(ep.name.find(L"16")==wstring::npos) cable=ep;
            }else outs.push_back(ep);
        }
        if(!outs.empty()){
            auto def=current();
            for(auto& out:outs) if(out.id==def.id) { std::swap(outs.front(),out); break; }
        }
    }
};
ComPtr<IAudioClient> client(const wstring& id){
    ComPtr<IAudioClient> c;
    check(lookup(id)->Activate(__uuidof(IAudioClient),CLSCTX_ALL,nullptr,&c)); return c;
}
struct Pair {float l,r;};
static_assert(sizeof(Pair)==8);
struct Model{
    separator_t sep;
    Pair delay[MUSIC_DELAY]{};
    int cursor=0;
    float amount=0,step;
    Model(int rate):step(1.f/(rate*0.025f)){separator_init(&sep,rate);}
    Pair process(Pair x,bool karaoke){
        // The firmware expects signed 16-bit PCM units.
        auto pcm=[](float f){return std::round(std::clamp(f*32768.f,-32768.f,32767.f));};
        float l=pcm(x.l),r=pcm(x.r);
        separator_sample(&sep,BACKING,&l,&r);
        Pair original=delay[cursor]; delay[cursor]=x;
        if(++cursor==MUSIC_DELAY) cursor=0;
        amount=std::clamp(amount+(karaoke?step:-step),0.f,1.f);
        return {original.l+(l/32768.f-original.l)*amount,original.r+(r/32768.f-original.r)*amount};
    }
};
struct Status{
    std::atomic<bool> karaoke{},strong{},stable{true},stop{},ready{};
    std::atomic<int> level{},volume{80},rate{},drops{},peakUs{},signalMs{};
    std::atomic<HRESULT> error{S_OK};
};
struct Audio{
    ComPtr<IAudioClient> cap,play;
    ComPtr<IAudioCaptureClient> reader;
    ComPtr<IAudioRenderClient> writer;
    std::unique_ptr<Model> model;
    Status& s;
    UINT32 size=0,rate=0,channels=0,goal=0;
    static constexpr int capacity=32768;
    Pair fifo[capacity]{};
    unsigned head=0,tail=0;
    double fraction=0;
    float gain=0;
    bool started=false;
    HANDLE event=CreateEvent(nullptr,FALSE,FALSE,nullptr);
    explicit Audio(Status& state):s(state){}
    ~Audio(){
        if(cap) cap->Stop();
        if(play) play->Stop();
        CloseHandle(event);
    }
    void open(const wstring& from,const wstring& to){
        if(from.empty()||from==to) throw E_INVALIDARG;
        cap=client(from); play=client(to);
        WAVEFORMATEX* f=nullptr;
        check(cap->GetMixFormat(&f));
        rate=f->nSamplesPerSec; channels=f->nChannels;
        bool ok=f->wBitsPerSample==32 && channels>=2 &&
            (f->wFormatTag==WAVE_FORMAT_IEEE_FLOAT || (f->wFormatTag==WAVE_FORMAT_EXTENSIBLE &&
             ((WAVEFORMATEXTENSIBLE*)f)->SubFormat==KSDATAFORMAT_SUBTYPE_IEEE_FLOAT));
        auto hr=ok && (rate==44100||rate==48000) ?
            cap->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_LOOPBACK,2000000,0,f,nullptr)
            :AUDCLNT_E_UNSUPPORTED_FORMAT;
        CoTaskMemFree(f); check(hr);
        check(cap->GetService(IID_PPV_ARGS(&reader)));
        WAVEFORMATEX stereo={WAVE_FORMAT_IEEE_FLOAT,2,rate,rate*8,8,32,0};
        check(play->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_EVENTCALLBACK |
            AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
            1500000,0,&stereo,nullptr));
        check(play->SetEventHandle(event));
        check(play->GetBufferSize(&size));
        check(play->GetService(IID_PPV_ARGS(&writer)));
        model=std::make_unique<Model>(rate);
        goal=std::min(size,rate*35/1000);
        s.rate=rate;
    }
    void push(Pair x){
        if(head-tail>=capacity) { tail+=rate/100; ++s.drops; }
        model->sep.strong=s.strong.load();
        model->sep.stable=s.stable.load();
        fifo[head++%capacity]=model->process(x,s.karaoke);
    }
    void pump(){
        float peak=0;
        for(int i=0;i<32;++i){
            UINT32 n=0; check(reader->GetNextPacketSize(&n));
            if(!n) break;
            BYTE* b=nullptr; DWORD flags;
            check(reader->GetBuffer(&b,&n,&flags,nullptr,nullptr));
            if(!n) break;
            auto a=(float*)b;
            for(UINT32 j=0;j<n;++j){
                Pair x{};
                if(!(flags&AUDCLNT_BUFFERFLAGS_SILENT)) x={a[j*channels],a[j*channels+1]};
                peak=std::max(peak,std::max(fabsf(x.l),fabsf(x.r)));
                push(x);
            }
            check(reader->ReleaseBuffer(n));
        }
        s.level=std::max(int(std::min(peak,1.f)*1000),s.level.load()*9/10);
        if(peak>0.0001f) s.signalMs=1000;
        else s.signalMs=std::max(0,s.signalMs.load()-10);
        UINT32 padding; check(play->GetCurrentPadding(&padding));
        if(padding>=goal) return;
        UINT32 n=goal-padding;
        // Allow a few input packets of slack. Adapt slowly to the two device clocks.
        int target=rate*40/1000;
        if(!started && head-tail>=n+target) started=true;
        if(!started) return;
        if(head-tail>rate/6) { tail=head-n-target; ++s.drops; }
        if(head-tail<n+2){
            if(!padding) ++s.drops;
            while(head-tail<n+2) push({});
        }
        double ratio=1.+std::clamp((int(head-tail)-int(n)-target)*0.0000007,-.002,.002);
        BYTE* b; check(writer->GetBuffer(n,&b));
        Pair* audio=(Pair*)b;
        float vol=s.volume.load()/100.f;
        for(UINT32 j=0;j<n;++j){
            gain+=.004f*(vol-gain);
            Pair a=fifo[tail%capacity],z=fifo[(tail+1)%capacity];
            auto mix=[&](float x,float y){return std::clamp((x+float(fraction)*(y-x))*gain,-1.f,1.f);};
            audio[j]={mix(a.l,z.l),mix(a.r,z.r)};
            fraction+=ratio;
            unsigned skip=unsigned(fraction);
            tail+=skip; fraction-=skip;
        }
        check(writer->ReleaseBuffer(n,0));
    }
    void run(){
        check(cap->Start()); check(play->Start());
        s.ready=true;
        LARGE_INTEGER frequency; QueryPerformanceFrequency(&frequency);
        while(!s.stop){
            if(WaitForSingleObject(event,1200)!=WAIT_OBJECT_0) throw HRESULT_FROM_WIN32(ERROR_TIMEOUT);
            LARGE_INTEGER a,b; QueryPerformanceCounter(&a);
            pump();
            QueryPerformanceCounter(&b);
            s.peakUs=std::max(s.peakUs.load(),int((b.QuadPart-a.QuadPart)*1000000/frequency.QuadPart));
        }
    }
};
void worker(Status& s,wstring from,wstring to){
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    if(FAILED(hr)){s.error=hr;return;}
    DWORD index=0;
    HANDLE task=AvSetMmThreadCharacteristicsW(L"Audio",&index);
    try{
        auto stream=std::make_unique<Audio>(s);
        stream->open(from,to);
        stream->run();
    }catch(HRESULT error){s.error=error;}catch(...){s.error=E_FAIL;}
    if(task) AvRevertMmThreadCharacteristics(task);
    CoUninitialize();
}

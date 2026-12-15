#pragma once
#include "audio.hpp"
// Windows provides no public default-render setter. This narrow COM ABI is
// optional: users can still select CABLE Input manually in Sound settings.
struct __declspec(uuid("f8679f50-850a-41cf-9c72-430f290290c8")) Policy: IUnknown{
    virtual HRESULT STDMETHODCALLTYPE reserved0()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved1()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved2()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved3()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved4()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved5()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved6()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved7()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved8()=0;
    virtual HRESULT STDMETHODCALLTYPE reserved9()=0;
    virtual HRESULT STDMETHODCALLTYPE SetDefaultEndpoint(LPCWSTR,ERole)=0;
};
void choose(const wstring& id,ERole role){
    CLSID cls;
    check(CLSIDFromString(L"{870af99c-171d-4f9e-af0d-e63df40c2bc9}",&cls));
    ComPtr<Policy> policy;
    check(CoCreateInstance(cls,nullptr,CLSCTX_ALL,IID_PPV_ARGS(&policy)));
    check(policy->SetDefaultEndpoint(id.c_str(),role));
}
struct Route{
    wstring cable,previous[2];
    HANDLE guard=nullptr;
    bool restore(){
        bool ok=true;
        for(int i=0;i<2;i++){
            if(previous[i].empty()||previous[i]==cable) continue;
            try{
                ERole r=ERole(i);
                if(current(r).id==cable) choose(previous[i],r);
            }catch(...){ok=false;}
        }
        return ok;
    }
    static int backup(DWORD pid,HANDLE armed,HANDLE done){
        HANDLE parent=OpenProcess(SYNCHRONIZE,FALSE,pid);
        if(!parent) return 1;
        Route r;
        try{
            r.cable=Devices().cable.id;
            if(r.cable.empty()) return 2;
            for(int i=0;i<2;i++) r.previous[i]=current(ERole(i)).id;
            SetEvent(armed);
            HANDLE handles[]={done,parent};
            if(WaitForMultipleObjects(2,handles,FALSE,INFINITE)==WAIT_OBJECT_0+1) r.restore();
        }catch(...){return 3;}
        return 0;
    }
    void start(const wstring& id){
        cable=id;
        for(int i=0;i<2;i++) previous[i]=current(ERole(i)).id;
        if(previous[0]==id&&previous[1]==id) return;
        // Inherit only the two private events. Guard snapshots endpoints before switching.
        SECURITY_ATTRIBUTES attr={sizeof(attr),nullptr,TRUE};
        HANDLE ready=CreateEvent(&attr,TRUE,FALSE,nullptr);
        guard=CreateEvent(&attr,TRUE,FALSE,nullptr);
        wchar_t path[MAX_PATH]; GetModuleFileNameW(nullptr,path,MAX_PATH);
        auto cmd=L"\""+wstring(path)+L"\" --guard "+std::to_wstring(GetCurrentProcessId())+
            L" "+std::to_wstring((uintptr_t)ready)+L" "+std::to_wstring((uintptr_t)guard);
        STARTUPINFOEXW si={}; si.StartupInfo.cb=sizeof(si);
        SIZE_T len=0; InitializeProcThreadAttributeList(nullptr,1,0,&len);
        vector<BYTE> space(len); si.lpAttributeList=(LPPROC_THREAD_ATTRIBUTE_LIST)space.data();
        PROCESS_INFORMATION pi={};
        HANDLE list[]={ready,guard};
        bool armed=false;
        if(InitializeProcThreadAttributeList(si.lpAttributeList,1,0,&len)){
            if(UpdateProcThreadAttribute(si.lpAttributeList,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,list,sizeof(list),nullptr,nullptr)
                && CreateProcessW(path,cmd.data(),nullptr,nullptr,TRUE,EXTENDED_STARTUPINFO_PRESENT,nullptr,nullptr,&si.StartupInfo,&pi)){
                HANDLE waits[]={ready,pi.hProcess};
                armed=WaitForMultipleObjects(2,waits,FALSE,6000)==WAIT_OBJECT_0;
                CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
            }
            DeleteProcThreadAttributeList(si.lpAttributeList);
        }
        CloseHandle(ready);
        if(!armed) throw E_ABORT;
        for(int i=0;i<2;i++) if(previous[i]!=id) choose(id,ERole(i));
    }
    bool finish(){
        bool ok=restore();
        if(guard){SetEvent(guard);CloseHandle(guard);guard=nullptr;}
        previous[0].clear(); previous[1].clear(); return ok;
    }
};

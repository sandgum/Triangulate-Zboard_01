#include "route.hpp"
#include <thread>
#include <commctrl.h>
#include <gdiplus.h>
using namespace Gdiplus;
constexpr int W=520,H=464;
constexpr DWORD bg=0xff10151e,card=0xff202938,mint=0xff65ebc2,ink=0xffedf4ff,dim=0xffa4b5cc;
HWND window,outputs,slider,dry,wet,strong,steady,action;
HFONT font;
float scale=1;
int px(float v){return int(v*scale+.5f);}
std::unique_ptr<Devices> devices;
::Status state;
Route route;
std::thread stream;
wstring hint;
bool routed=false;
bool running(){return stream.joinable();}
void box(Graphics& g,DWORD color,int x,int y,int w,int h,int r=12){
    GraphicsPath path;
    int d=2*r;
    path.AddArc(x,y,d,d,180,90);path.AddArc(x+w-d,y,d,d,270,90);
    path.AddArc(x+w-d,y+h-d,d,d,0,90);path.AddArc(x,y+h-d,d,d,90,90);
    path.CloseFigure();SolidBrush brush(color);g.FillPath(&brush,&path);
}
void label(Graphics& g,wstring s,int x,int y,float size,DWORD color=ink,bool bold=false,int width=0){
    Gdiplus::Font f(L"Segoe UI",size,bold?FontStyleBold:FontStyleRegular,UnitPixel);
    SolidBrush brush(color); StringFormat fmt;
    if(width) fmt.SetAlignment(StringAlignmentCenter);
    fmt.SetFormatFlags(StringFormatFlagsNoWrap);
    g.DrawString(s.c_str(),-1,&f,RectF(float(x),float(y),float(width?width:W-x),size*2),&fmt,&brush);
}
void refresh(){
    if(running())return;
    SendMessageW(outputs,CB_RESETCONTENT,0,0);
    devices.reset();
    try{
        devices=std::make_unique<Devices>();
        for(auto& out:devices->outs) SendMessageW(outputs,CB_ADDSTRING,0,(LPARAM)out.name.c_str());
        SendMessageW(outputs,CB_SETCURSEL,0,0);
        if(devices->cable.id.empty()) hint=L"CABLE Input missing. Restart Windows after setup.";
        else if(devices->outs.empty()) hint=L"Connect headphones or speakers, then refresh.";
        else hint=L"Start to route Windows playback through VB-CABLE.";
    }catch(...){hint=L"Check Windows sound settings, then refresh.";}
    InvalidateRect(window,nullptr,FALSE);
}
void update(){
    EnableWindow(outputs,!running());
    EnableWindow(GetDlgItem(window,5),!running());
    for(auto b:{dry,wet,strong,steady,action,window}) InvalidateRect(b,nullptr,FALSE);
    SetWindowTextW(action,running()?L"Stop and restore":L"Start listening");
}
void finish(wstring msg){
    if(!route.finish()) msg=L"Select your usual output in Windows Sound settings.";
    routed=false;state.stop=true;
    if(running()) stream.join();
    hint=msg;
    state.level=0; update();
}
void begin(){
    int i=int(SendMessageW(outputs,CB_GETCURSEL,0,0));
    if(!devices || devices->cable.id.empty() || i<0 || i>=int(devices->outs.size())){refresh();return;}
    state.ready=false;state.stop=false;state.error=S_OK;state.signalMs=0;
    state.drops=0;state.peakUs=0;
    hint=L"Opening audio devices…";
    try{stream=std::thread(worker,std::ref(state),devices->cable.id,devices->outs[i].id);}
    catch(...){hint=L"Could not start the audio thread.";}
    update();
}
void tick(){
    if(!running())return;
    if(state.error){
        wchar_t code[24];swprintf_s(code,L"%08X",unsigned(state.error.load()));
        finish(state.error==AUDCLNT_E_UNSUPPORTED_FORMAT?L"Set CABLE Input to stereo, 44.1 or 48 kHz.":L"Audio stopped ("+wstring(code)+L"). Refresh the devices.");
        return;
    }
    if(!routed && state.ready){
        try{route.start(devices->cable.id);routed=true;}
        catch(...){finish(L"Select CABLE Input in Sound settings, then start.");return;}
    }
    if(routed){
        hint=state.signalMs?L"Live   ·   "+std::to_wstring(state.rate/1000)+
            (state.rate==44100?L".1":L"")+L" kHz   ·   "+std::to_wstring(MUSIC_DELAY*1000/state.rate)+L" ms model delay":
            L"Waiting for audio. Set your player to Default output.";
    }
    RECT area={0,px(335),px(W),px(398)};
    InvalidateRect(window,&area,FALSE);
}
void paint(HWND h){
    PAINTSTRUCT ps;HDC dc=BeginPaint(h,&ps);
    Bitmap bmp(px(W),px(H),PixelFormat32bppPARGB);
    {
        Graphics g(&bmp); g.Clear(Color(bg));g.ScaleTransform(scale,scale);
        g.SetTextRenderingHint(TextRenderingHintAntiAliasGridFit);g.SetSmoothingMode(SmoothingModeAntiAlias);
        for(int i=0;i<5;i++){
            int v[]={10,20,29,16,8};box(g,mint,30+i*6,35-v[i]/2,4,v[i],2);
        }
        label(g,L"ZBOARD    /    LIVE",68,24,15,mint,true);
        label(g,L"STEREO KARAOKE",340,26,12,dim,true);
        label(g,L"Vocal removal",27,59,31,ink,true);
        label(g,L"Steady protects the backing. Strong cuts more vocals.",29,108,15,dim);
        label(g,L"PLAY THROUGH",29,215,12,dim,true);
        label(g,L"Output level",29,295,15,ink,true);
        label(g,std::to_wstring(state.volume)+L"%",446,295,15,mint,true);
        int bars=int(50*std::sqrt(state.level/1000.f));
        for(int i=0;i<50;i++)box(g,i<bars?mint:card,30+i*9,340,6,10,2);
        label(g,hint,28,362,14,dim);
    }
    Graphics screen(dc);screen.DrawImage(&bmp,0,0,px(W),px(H));
    EndPaint(h,&ps);
}
void drawButton(DRAWITEMSTRUCT* d){
    Graphics g(d->hDC); g.ScaleTransform(scale,scale); g.SetSmoothingMode(SmoothingModeAntiAlias);
    g.SetTextRenderingHint(TextRenderingHintAntiAliasGridFit);
    int id=d->CtlID;
    bool selected=id==1?!state.karaoke:id==8?state.karaoke&&state.stable:id==2?state.karaoke&&!state.strong&&!state.stable:id==7?state.karaoke&&state.strong:id==3&&!running();
    int w=id==3?460:id==5?90:109;
    int h=id==3?46:id==5?32:54;
    auto text=id==1?L"Original":id==8?L"Steady":id==7?L"Strong":id==2?L"Balanced":id==3?(running()?L"Stop and restore":L"Start listening"):L"Refresh";
    g.Clear(Color(bg));
    box(g,(d->itemState&ODS_SELECTED)?0xff71aac6:selected?mint:card,0,0,w,h,10);
    label(g,text,0,id==5?6:id==3?11:14,id==5?14.f:17.f,selected?bg:ink,true,w);
    if(d->itemState&ODS_FOCUS){Pen pen(Color(0xff618c9e),1);g.DrawLine(&pen,24,h-5,w-24,h-5);}
}
LRESULT CALLBACK proc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    switch(msg){
    case WM_CREATE:{
        window=h;
        font=CreateFontW(-px(15),0,0,0,FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
        auto child=[&](LPCWSTR cls,LPCWSTR text,DWORD flags,int id,int x,int y,int w,int height){
            auto a=CreateWindowW(cls,text,WS_CHILD|WS_VISIBLE|WS_TABSTOP|flags,px(x),px(y),px(w),px(height),h,(HMENU)(INT_PTR)id,nullptr,nullptr);
            SendMessageW(a,WM_SETFONT,(WPARAM)font,TRUE);return a;
        };
        dry=child(L"BUTTON",L"Original",BS_OWNERDRAW,1,30,145,109,54);
        steady=child(L"BUTTON",L"Steady",BS_OWNERDRAW,8,147,145,109,54);
        wet=child(L"BUTTON",L"Balanced",BS_OWNERDRAW,2,264,145,109,54);
        strong=child(L"BUTTON",L"Strong",BS_OWNERDRAW,7,381,145,109,54);
        outputs=child(L"COMBOBOX",L"",CBS_DROPDOWNLIST|WS_VSCROLL,4,30,243,360,216);
        SendMessageW(outputs,CB_SETITEMHEIGHT,-1,px(26));
        child(L"BUTTON",L"Refresh",BS_OWNERDRAW,5,400,242,90,32);
        slider=child(TRACKBAR_CLASS,L"Output level",TBS_NOTICKS,6,145,293,283,28);
        SendMessageW(slider,TBM_SETRANGE,TRUE,MAKELONG(0,100));
        SendMessageW(slider,TBM_SETPOS,TRUE,state.volume);
        action=child(L"BUTTON",L"Start listening",BS_OWNERDRAW,3,30,397,460,46);
        state.karaoke=true;refresh();SetTimer(h,1,60,nullptr);return 0;
    }
    case WM_DRAWITEM:drawButton((DRAWITEMSTRUCT*)lp);return TRUE;
    case WM_PAINT:paint(h);return 0;
    case WM_ERASEBKGND:return 1;
    case WM_CTLCOLORSTATIC:{
        static HBRUSH brush=CreateSolidBrush(RGB(16,21,30));return (LRESULT)brush;
    }
    case WM_HSCROLL:
        state.volume=int(SendMessageW(slider,TBM_GETPOS,0,0));
        InvalidateRect(h,nullptr,FALSE);return 0;
    case WM_COMMAND:
        if(LOWORD(wp)==1||LOWORD(wp)==2||LOWORD(wp)==7||LOWORD(wp)==8){
            if(LOWORD(wp)!=1){state.strong=LOWORD(wp)==7;state.stable=LOWORD(wp)==8;}
            state.karaoke=LOWORD(wp)!=1; update();
        }
        if(LOWORD(wp)==3){if(running())finish(L"Stopped. Previous Windows output restored.");else begin();}
        if(LOWORD(wp)==5) refresh();
        return 0;
    case WM_TIMER:tick();return 0;
    case WM_QUERYENDSESSION:if(running())finish(L"Stopped.");return TRUE;
    case WM_CLOSE:if(running())finish(L"Stopped.");DestroyWindow(h);return 0;
    case WM_DESTROY:DeleteObject(font);PostQuitMessage(0);return 0;
    }
    return DefWindowProcW(h,msg,wp,lp);
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,PWSTR,int){
    CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    int argc;auto args=CommandLineToArgvW(GetCommandLineW(),&argc);
    if(argc==5 && wstring(args[1])==L"--guard")
        return Route::backup(_wtoi(args[2]),(HANDLE)_wcstoui64(args[3],nullptr,10),(HANDLE)_wcstoui64(args[4],nullptr,10));
    LocalFree(args);
    auto lock=CreateMutex(nullptr,FALSE,L"Local\\ZboardLiveMixer");
    if(GetLastError()==ERROR_ALREADY_EXISTS){
        HWND other=FindWindowW(L"ZboardMixer",nullptr);
        if(other){ShowWindow(other,SW_RESTORE);SetForegroundWindow(other);}
        return 0;
    }
    SetProcessDPIAware();scale=GetDpiForSystem()/96.f;
    GdiplusStartupInput input;ULONG_PTR token;GdiplusStartup(&token,&input,nullptr);
    InitCommonControls();
    WNDCLASSW wc={};wc.lpfnWndProc=proc;wc.hInstance=instance;wc.lpszClassName=L"ZboardMixer";
    wc.hCursor=LoadCursor(nullptr,IDC_ARROW);wc.hIcon=LoadIcon(nullptr,IDI_APPLICATION);RegisterClassW(&wc);
    DWORD style=WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX|WS_CLIPCHILDREN;
    RECT rect={0,0,px(W),px(H)};AdjustWindowRect(&rect,style,FALSE);
    auto h=CreateWindowW(wc.lpszClassName,L"Zboard Live – Steady Karaoke",style,CW_USEDEFAULT,CW_USEDEFAULT,
        rect.right-rect.left,rect.bottom-rect.top,nullptr,nullptr,instance,nullptr);
    if(!h) return 1;
    ShowWindow(h,SW_SHOW);
    MSG m;
    while(GetMessageW(&m,nullptr,0,0)>0){
        if(!IsDialogMessageW(h,&m)){TranslateMessage(&m);DispatchMessageW(&m);}
    }
    GdiplusShutdown(token);CoUninitialize();CloseHandle(lock);return 0;
}



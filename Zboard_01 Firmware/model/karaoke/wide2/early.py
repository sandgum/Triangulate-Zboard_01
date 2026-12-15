from benchmark import *
work,root=map(Path,sys.argv[1:])
torch.set_num_threads(3)
records=items(work,root)
data={}
with torch.inference_mode():
    for name in ['w8','refit1']:
        net=load(name,True)
        for i in range(100,146):
            rate=records[i][-1]
            v,a,zv,za=prepare(net,*get(records[i]),rate,'cpu')
            prior=torch.from_numpy(np.load(work/'karaoke/stable'/('mask%03d.npy'%i))[:,0]).float()[None]
            z=predict(net,net.features(za+zv))
            profiles=['original','even','clear','firm','smooth','blend']
            mask=torch.cat([mask_profile(prior,z,rate,PROFILES[p]) for p in profiles])
            scores=measure(net,rate,v,a,net.synth(zv*mask),net.synth(za*mask)).numpy()
            for p,r in zip(profiles,scores):data.setdefault(name+' '+p,[]).append(r)
        for n,d in data.items():
            if n.startswith(name):print(n,np.median(d,axis=0)[[0,1,5,6,7,10]].round(2),flush=True)

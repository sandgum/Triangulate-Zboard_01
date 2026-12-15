from teacher import *
root=Path(sys.argv[1])
t=Teacher()
songs=[]
for path in [*sorted((root/'references').glob('mvsep_*.npz'))[:5],root/'pairs/8895fb573fb56a70cbc1040cf526de9e33beb23e.npz']:
    with np.load(path) as d:
        v=d['voice' if 'voice' in d.files else 'vocals'].astype('f')
        x=d['mix'].astype('f') if 'mix' in d.files else v+d['backing'].astype('f')
        start=np.argmax([v[i:i+CHUNK].std() for i in range(0,len(v)-CHUNK,CHUNK)])*CHUNK
        songs.append([x[start:start+CHUNK],v[start:start+CHUNK]])
x,v=torch.tensor(np.array(songs),device='cuda').transpose(-1,-2).unbind(1)
p=t(x)
def report(z):
    return z.std((1,2)).tolist()
print('in',report(x),'old',report(v),'new',report(p),'error',report(p-v))
print(torch.cuda.max_memory_allocated()/1e9,torch.cuda.max_memory_reserved()/1e9)
print(t.w['layers.0.0.layers.0.0.rotary_embed.freqs'])

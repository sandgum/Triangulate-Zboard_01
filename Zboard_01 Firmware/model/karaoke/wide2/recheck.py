"""Regenerate desktop estimates for the development set. Kept outside labels/."""
from relabel import *
def main(root):
    folder=Path("dev");folder.mkdir(exist_ok=True)
    files=sorted((root/'references').glob('mvsep_*.npz'))
    assert len(files)==100
    model=Teacher()
    for i,p in enumerate(files):
        path=folder/(p.stem+'.npy')
        if path.exists():continue
        with np.load(p,allow_pickle=False) as d:x=d['mix'].astype('f')
        assert x.shape==(705600,2)
        y,_=estimate(model,x,3)
        tmp=path.with_suffix('.tmp')
        with tmp.open('wb') as f:np.save(f,y,allow_pickle=False)
        os.replace(tmp,path)
        if i%10==9:print('reference',i+1,flush=True)
if __name__=='__main__':main(Path(sys.argv[1]))

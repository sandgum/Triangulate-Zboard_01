"""Export the 2048-point attack model, then evaluate its real streaming code."""
from pathlib import Path
import sys
import subprocess
import torch
from benchmark import compile_student, benchmark
from genres import evaluate
from windowed import Windowed
from train import export

if __name__=='__main__':
    root,out=map(Path,sys.argv[1:3])
    folder=out/'more'/'delayed'
    folder.mkdir(exist_ok=True)
    net=Windowed('attack')
    net.load_state_dict(torch.load(out/'more/attack.pt',map_location='cpu',weights_only=True))
    weights=folder/'attack.h'
    export(net.net,weights)
    weights.write_text('// STEM_DELAYED 2048, 8 future hops. Exported by model/delayed.py\n'+
                       weights.read_text(),newline='\n')
    lib=compile_student(weights,folder)
    lib=lib.replace(folder/('delayed'+lib.suffix))
    subprocess.run([sys.executable,str(Path(__file__).with_name('verify.py')),str(lib),
        str(root/'heldout'),'--demo',str(folder/'Compare.html'),'--compare',
        str(out/'warp_baseline'/('baseline'+lib.suffix)),str(out/'more/combined'/('combined'+lib.suffix)),
        '--delayed'],check=True)
    benchmark(root/'references',[lib],folder/'delayed.csv')
    evaluate(out/'genre',root/'heldout',[lib],folder/'genres.csv')

"""Evaluate the augmented INT8 model with the newly distilled local head."""
from pathlib import Path
import sys
from benchmark import compile_student, benchmark
from genres import evaluate

if __name__=='__main__':
    root,out=map(Path,sys.argv[1:3])
    folder=out/'more'/'combined'
    folder.mkdir(exist_ok=True)
    lib=compile_student(out/'warp_int8/model.h',folder,True,out/'more/adapt4096.h')
    lib=lib.replace(folder/('combined'+lib.suffix))
    benchmark(root/'references',[lib],folder/'combined.csv')
    evaluate(out/'genre',root/'heldout',[lib],folder/'genres.csv')

"""Generate local paired training estimates from the CC BY finished mixes in finished.csv."""
import csv
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import sys
import io
import zipfile

import numpy as np
import soundfile as sf
import torch
from demucs.apply import apply_model
from demucs.htdemucs import HTDemucs
from safetensors.torch import load_file
from scipy.signal import resample_poly


def check(path, expected, algorithm='sha256'):
    with path.open('rb') as f:
        if hashlib.file_digest(f, algorithm).hexdigest() != expected:
            raise ValueError(f'Unexpected checksum for {path}')


def load_teacher(root):
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    print('HTDemucs on', device, flush=True)
    config = root/'teacher.json'
    weights = root/'teacher.safetensors'
    check(config, '12540373de858920b60002ebfbe17738860dbf2e89df625dc3b7875af2d28491')
    check(weights, 'd9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd')
    kw = json.loads(json.loads(config.read_text())['kwargs'])
    seg = kw['segment']
    kw['segment'] = Fraction(seg['numerator'],seg['denominator'])
    model = HTDemucs(**kw)
    model.load_state_dict(load_file(str(weights)))
    model.eval().to(device)
    print('Parameters',sum(p.numel() for p in model.parameters()),flush=True)
    def predict(x):
        mix = torch.from_numpy(x.T.copy())
        ref = mix.mean(0)
        with torch.inference_mode():
            pred = apply_model(model, ((mix-ref.mean())/ref.std().clamp_min(1e-7))[None],
                               shifts=0, overlap=.25, device=device, split=True)
        return {key: pred[0,model.sources.index(key)].cpu().numpy().T*ref.std().item()
                for key in ('vocals','drums','bass')}

    return predict


def main(root):
    predict = load_teacher(root)
    if '--benchmark' in sys.argv:
        out = root/'references'
        out.mkdir(exist_ok=True)
        with zipfile.ZipFile(root/'mvsep.zip') as z:
            for i in range(100):
                name=f'melody_{i:03d}_mixture.wav'
                dest=out/f'mvsep_{i:03d}.npz'
                if dest.exists():
                    continue
                x,fs=sf.read(io.BytesIO(z.read(name)),always_2d=True,dtype='float32')
                assert fs==44100 and x.shape==(60*fs,2)
                # Fixed, unseen centre excerpt from every mix. No labels enter training.
                x=x[22*fs:38*fs]
                result=predict(x)
                np.savez(dest,mix=x,**{k:v.astype('float16') for k,v in result.items()})
                print(i+1,'/ 100',name,flush=True)
        return

    out = root/'pairs'
    out.mkdir(exist_ok=True)
    for row in csv.DictReader((root/'finished.csv').read_text(encoding='utf-8-sig').splitlines()):
        source = root/'finished'/(row['sha1']+'.mp3')
        dest = out/(row['sha1']+'.npz')
        if dest.exists():
            continue
        check(source,row['sha1'],'sha1')
        x,rate = sf.read(source,always_2d=True,dtype='float32')
        if rate != 44100:
            x = resample_poly(x,44100,rate,axis=0)
        if x.shape[1] == 1:
            x = np.repeat(x,2,axis=1)
        # Middle 90 s per track bounds RAM and avoids intro/outro bias.
        start = max(0,(len(x)-90*44100)//2)
        x = x[start:start+90*44100]
        result=predict(x)
        voice=result['vocals']
        # Enforce exact mixture consistency. The residual includes prediction errors.
        if not np.isfinite(voice).all():
            raise ValueError('Invalid output')
        np.savez(dest,voice=voice,backing=x-voice)
        print(row['title'], 'vocal RMS',round(float(voice.std()),4),flush=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))

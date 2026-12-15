"""Check the compiled C model on both stems of Under My Skin (kept out of training)."""
import argparse
import ctypes as ct
import base64
import io
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


def snr(ref, out):
    return 10*np.log10(np.mean(ref**2)/np.mean((ref-out)**2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('library', type=Path)
    ap.add_argument('test_dir', type=Path)
    ap.add_argument('--demo', type=Path, help='Write a standalone local listening test')
    ap.add_argument('--compare',type=Path,nargs=2,metavar=('BASELINE','INT8'),
                    help='Include baseline and unblended INT8 vocals in a blend demo')
    ap.add_argument('--adapted',action='store_true',help='Label a blend using the expanded training set')
    ap.add_argument('--delayed',action='store_true',help='Compare the delayed model with the current and combined models')
    args = ap.parse_args()
    kernel = ct.CDLL(str(args.library.resolve()))
    audio = np.ctypeslib.ndpointer(dtype=np.int16, ndim=2, flags='C_CONTIGUOUS')
    out = np.ctypeslib.ndpointer(dtype=np.float32, ndim=2, flags='C_CONTIGUOUS')
    kernel.run.argtypes = [audio, out, ct.c_int, ct.c_int, ct.c_int]
    kernel.run.restype = ct.c_int
    stems = []
    for name in ['voice','backing']:
        x, fs = sf.read(args.test_dir/(name+'.wav'), dtype='float32')
        assert fs == 44100
        stems.append(x)
    for rate in (44100,48000):
        v, a = [resample_poly(x,rate,fs,axis=0) if rate!=fs else x for x in stems]
        # Match average levels at -5 dB vocal-to-backing ratio. Keep original stereo.
        v = v * (a.std()/v.std()) * 10**(-5/20)
        scale = 30000/np.max(np.abs(v+a))
        src = np.rint((v+a)*scale).astype('i2')
        def separate(mode, data):
            dest = np.empty(data.shape,dtype='f')
            size = kernel.run(data,dest,len(data),rate,mode)
            assert np.isfinite(dest).all()
            if mode == 2:
                print('State bytes',size)
            return dest/scale

        voice = separate(2,src)
        music = separate(1,src)
        assert np.max(np.abs(voice+music-src/scale)) < .00001
        print(rate,'Hz, source / C kernel waveform SNR (dB)')
        print('vocal',snr(v,v+a),snr(v,voice))
        print('backing',snr(a,v+a),snr(a,music))
        old = ((v+a)[:,0]-(v+a)[:,1])[:,None]/2
        print('old L-R backing',snr(a,old))
        assert not np.any(separate(1,np.zeros((4096,2),dtype='i2')))
        if args.demo and rate == 44100:
            # A hand-auditioned sung passage from a separate, held-out recording.
            # The two HTDemucs estimates sum to the original finished mix.
            pair = args.test_dir.parent/'pairs'/'8895fb573fb56a70cbc1040cf526de9e33beb23e.npz'
            with np.load(pair) as tracks:
                v = tracks['voice']
                a = tracks['backing']
            length, start = 16*rate, 24*rate
            scale = 30000/np.max(np.abs(v+a))
            src = np.rint((v+a)*scale).astype('i2')
            voice = separate(2,src)
            music = separate(1,src)
            print('Here Lies, agreement with teacher only, vocal / backing SNR',snr(v,voice),snr(a,music))
            assert np.max(np.abs(voice+music-src/scale)) < .00001
            out = Path(__file__).with_name('listen.html').read_text(encoding='utf-8')
            parts = dict(mix=a+v,backing=music,voice=voice,truth=v)
            if args.compare:
                for name,lib in zip(('baseline','int8'),args.compare):
                    other = ct.CDLL(str(lib.resolve()))
                    other.run.argtypes = kernel.run.argtypes
                    dest = np.empty(src.shape,dtype='f')
                    other.run(src,dest,len(src),rate,2)
                    parts[name] = dest/scale
                out = out.replace('<h1>Here Lies','<h1>Here Lies · Model comparison')
                out = out.replace('Karaoke<small>', 'Blend · Karaoke<small>')
                out = out.replace('A cappella<small>', 'Blend · A cappella<small>')
                out = out.replace('</div>\n<canvas', '''<button aria-pressed="false">Current firmware<small>0.2.0 vocals</small></button>
<button aria-pressed="false">INT8 model<small>Recurrent vocals alone</small></button>
</div>
<canvas''').replace("'@truth@']", "'@truth@','@baseline@','@int8@']")
                out = out.replace('The two estimates come from the firmware’s C algorithm running on this PC.',
                    'The blend combines the current and INT8 models. All firmware estimates were rendered on this PC.')
                if args.adapted:
                    out = out.replace('the current and INT8 models','the retrained small model and the INT8 model')
                    out = out.replace('Here Lies · Model comparison','Here Lies · Expanded training')
                if args.delayed:
                    out = out.replace('Blend ·','Lookahead ·').replace('INT8 model<small>Recurrent vocals alone',
                        'INT8 blend<small>Retrained model + recurrent vocals')
                    out = out.replace('The blend combines the current and INT8 models.',
                        'The lookahead model uses eight future frames. Playback is time-aligned for comparison.')
            for name,x in parts.items():
                stream = io.BytesIO()
                sf.write(stream,x[start:start+length]*scale/36000,rate,format='WAV',subtype='PCM_16')
                sf.write(args.demo.parent/(name+'.wav'),x[start:start+length]*scale/36000,rate,subtype='PCM_16')
                out = out.replace('@'+name+'@',base64.b64encode(stream.getvalue()).decode())
            args.demo.write_text(out,encoding='utf-8')


if __name__ == '__main__':
    main()

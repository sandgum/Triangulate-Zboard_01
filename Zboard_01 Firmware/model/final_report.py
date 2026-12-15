"""Summarise full-corpus selection, with compiled checks kept separate from GPU estimates."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import statistics
from prune_rejected import rows

FIELDS=['voice_snr_db','backing_snr_db','drum_transfer_db','voice_transfer_db','treble_snr_db']


def med(records,key):
    return round(statistics.median(float(r[key]) for r in records),3)


def metrics(scores,genres,songs):
    synth=[r for r in genres if r['genre']=='Electronica']
    if (len(scores),len(genres),len(synth))!=(100,46,12):
        raise ValueError('Incomplete comparison')
    return ([med(scores,k) for k in FIELDS]+[med(genres,'instrument_leakage_db'),
             med(genres,'mixed_voice_snr_db'),med(synth,'instrument_leakage_db'),
             med(synth,'mixed_voice_snr_db')]+[round(x,3) for x in songs])


def report(out):
    records=[]
    for tag in ['first','refined','mixes','refined_mix']:
        scores,genres,songs=[rows(out/(tag+suffix+'.csv')) for suffix in ('','-genres','-songs')]
        for name in sorted({r['model'] for r in genres}):
            take=lambda data:[r for r in data if r['model']==name]
            voice=[float(r['voice_snr_db']) for r in take(songs)]
            assert len(voice)==3
            records.append([name,'GPU',*metrics(take(scores),take(genres),voice)])
    for name in ['lean_mix','large_refined','full_mix_refined']:
        folder=out/name
        if not (folder/'genres.csv').exists():
            continue
        lines=(folder/'verify.log').read_text().splitlines()
        real=[float(x.split()[-1]) for x in lines if x.startswith('vocal ')]
        demo,=[float(x.split()[-2]) for x in lines if x.startswith('Here Lies')]
        assert len(real)==2
        records.append([name,'C',*metrics(rows(folder/'scores.csv'),rows(folder/'genres.csv'),real+[demo])])
    with (out/'comparison.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['model','implementation',*FIELDS,'all_leakage_db','all_voice_db','synth_leakage_db',
                         'synth_voice_db','true_voice_44100_db','true_voice_48000_db','here_lies_db'])
        writer.writerows(records)
    tracks=rows(out/'accepted.csv')
    assert len(tracks)==len({r['sha1'] for r in tracks})
    credits=[{k:r[k] for k in ('artist','title','identifier','filename','license','sha1','tags')}|
             {'source':'https://archive.org/details/'+r['identifier']} for r in tracks]
    (out/'credits.json').write_text(json.dumps(credits,ensure_ascii=False,indent=1),encoding='utf8')
    files=list(out.glob('*.pt'))+list(out.glob('*.h'))+list(out.glob('*.bin'))+list((out/'demo').glob('*.html'))
    with (out/'SHA256SUMS').open('w') as f:
        for file in sorted(files):
            f.write(hashlib.sha256(file.read_bytes()).hexdigest()+'  '+file.relative_to(out).as_posix()+'\n')


if __name__=='__main__':
    report(Path(sys.argv[1]))

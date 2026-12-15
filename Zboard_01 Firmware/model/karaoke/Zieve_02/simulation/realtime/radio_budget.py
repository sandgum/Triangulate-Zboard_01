"""Report measured startup heaps separately from traffic and service allowances."""
from pathlib import Path
import csv, re

def save(name,data):
    with open(name+'.csv','w',newline='') as out:
        w=csv.DictWriter(out,fieldnames=data[0].keys())
        w.writeheader()
        w.writerows(data)

def capture(name):
    text=Path(name+'.log').read_text()
    assert '"psram":16777216' in text and '"mhz":320' in text and '"harts":2' in text
    return {line.split()[1]:{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
            for line in text.splitlines() if line.startswith('ZAPP ')}

m=capture('station')
assert 'wifi_started' in m and 'bt_controller' in m
save('startup',[dict(stage=k,**v) for k,v in m.items()])
bt=m['wifi_started']['internal']-m['bt_controller']['internal']
host=max(0,96*1024-bt)  # Combined BT allowance, less controller already counted
extras=32*1024          # Service stacks, controls, OTA
free=m['bt_controller']
# Standalone probe already reserved a 32 KiB PCM stream. It exists in the app
# snapshot too, so only subtract the remaining queues from application PSRAM.
extra_psram=7*512*1024
rows=[]
for rx,tx in [(0,0),(4,4),(8,8),(16,16),(32,32)]:
    traffic=1600*(rx+tx)
    remain=free['internal']-host-extras-traffic
    rows.append(dict(rx=rx,tx=tx,packet_allowance=1600,traffic=traffic,bt_controller_delta=bt,
        reserved_bt_remaining=host,services=extras,projected_internal=remain,
        projected_psram=free['external']-extra_psram,margin_above_32KiB=remain-32*1024))
save('radio_budget',rows)
print('network + Wi-Fi',m['audio']['internal']-m['wifi_started']['internal'],'controller',bt)
print('Internal bytes and PSRAM bytes by RX/TX buffer count')
for r in rows:print(r['rx'],r['projected_internal'],r['projected_psram'])

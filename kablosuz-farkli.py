from mininet.node import Controller
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference
from threading import Thread
import threading, time, re, subprocess

# ─────────────────────────────────────────────
#  SENARYO: 1→2→3→4→0
#  1: (-10,0)  2: (0,0)  3: (10,0)  4: (20,0)  0: (-20,0)
#  AP1 merkez (-20,0), AP2 merkez (20,0), her ikisi range=30
# ─────────────────────────────────────────────

lock = threading.Lock()
state = {"ap": "?", "ssid": "?", "x": -10.0}

# ── Ortak yardımcı ──────────────────────────

def current_ssid(sta):
    out = sta.cmd("iw dev sta1-wlan0 link | grep SSID").strip()
    return out.replace("SSID:", "").strip() if "SSID" in out else "disconnected"

def current_ap_name(ssid):
    return "AP1" if ssid == "ap1-ssid" else ("AP2" if ssid == "ap2-ssid" else "?")

# ── Thread 1: AP / Roaming takibi ───────────

def ap_monitor(sta, stop_evt):
    prev_ssid = None
    print("\n=== AP TAKIBI BASLADI ===\n")
    t = 0
    while not stop_evt.is_set() and t <= 100:
        ssid = current_ssid(sta)
        ap   = current_ap_name(ssid)
        x    = float(sta.position[0])

        with lock:
            state.update(ap=ap, ssid=ssid, x=x)

        if ssid != prev_ssid:
            tag = "[START]" if prev_ssid is None else "[ROAMING]"
            with lock:
                print(f"{tag} t={t:03d}s | {prev_ssid} → {ssid} | ap={ap} | x={x:.1f}")
            prev_ssid = ssid

        t += 1
        time.sleep(1)

    print("\n=== AP TAKIBI BITTI ===\n")

# ── Thread 2: Ping ölçümü ────────────────────

def ping_monitor(sta, stop_evt):
    stats = {}   # stage → {sent, recv, delays}

    def record(stage, ok, delay=None):
        s = stats.setdefault(stage, {"sent": 0, "recv": 0, "delays": []})
        s["sent"] += 1
        if ok:
            s["recv"]   += 1
            s["delays"].append(delay)

    print("=== PING OLCUMU BASLADI ===\n")
    t = 0
    while not stop_evt.is_set() and t <= 100:
        with lock:
            ap, ssid, x = state["ap"], state["ssid"], state["x"]

        stage = get_stage(t)

        proc = sta.popen("ping -c1 -W1 10.0.0.2", shell=True,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            out, _ = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill(); out = ""

        m = re.search(r"time=([\d.]+)\s*ms", out)
        if m:
            d = float(m.group(1))
            record(stage, True, d)
            with lock:
                print(f"[OK  ] t={t:03d}s | {stage:<22} | ap={ap:<3} | x={x:6.1f} | {d:.1f} ms")
        else:
            record(stage, False)
            with lock:
                print(f"[LOSS] t={t:03d}s | {stage:<22} | ap={ap:<3} | x={x:6.1f} | KAYIP")

        t += 1
        time.sleep(1)

    # ── Özet ──
    print("\n=== STAGE OZETI ===")
    for stage, s in stats.items():
        sent, recv = s["sent"], s["recv"]
        loss = 100 * (sent - recv) / sent if sent else 0
        delays = s["delays"]
        avg = sum(delays) / len(delays) if delays else 0
        print(f"  {stage:<22} sent={sent:<3} recv={recv:<3} loss={loss:5.1f}%  avg={avg:.1f}ms")
    print("=== PING BITTI ===\n")

def get_stage(t):
    if   t <  10: return "1->2 hareket"
    elif t <  20: return "2 bekleme"
    elif t <  30: return "2->3 hareket"
    elif t <  40: return "3 bekleme"
    elif t <  50: return "3->4 hareket"
    elif t <  70: return "4 bekleme"
    else:         return "4->0 donus"

# ── Mobility koordinatları ───────────────────

def build_coords():
    coords = []

    def pt(x): coords.append(f"{x:.4f},0.0000,0.0000")
    def move(x0, x1, secs):
        step = (x1 - x0) / secs
        for i in range(1, secs + 1):
            pt(x0 + step * i)
    def wait(x, secs):
        for _ in range(secs): pt(x)

    move(-10.0, 0.0,  10)   # 1→2  (t=1..10)
    wait( 0.0,        10)   # 2 bekle (t=11..20)
    move( 0.0, 10.0,  10)   # 2→3  (t=21..30)
    wait(10.0,        10)   # 3 bekle (t=31..40)
    move(10.0, 20.0,  10)   # 3→4  (t=41..50)
    wait(20.0,        20)   # 4 bekle (t=51..70)
    move(20.0,-20.0,  40)   # 4→0  (t=71..110)

    return coords

# ── Topoloji ─────────────────────────────────

def topology():
    net = Mininet_wifi(controller=Controller, link=wmediumd,
                       wmediumd_mode=interference)

    info("*** Dugumler ekleniyor\n")
    c0   = net.addController('c0')

    sta1 = net.addStation('sta1', ip='10.0.0.1/8',
                          mac='00:00:00:00:00:01',
                          position='-10.0,0.0,0.0', range=5)

    sta2 = net.addStation('sta2', ip='10.0.0.2/8',
                          mac='00:00:00:00:00:02',
                          position='-20.0,5.0,0.0', range=5)

    ap1  = net.addAccessPoint('ap1', ssid='ap1-ssid', mode='g', channel='1',
                              mac='00:00:00:00:01:01',
                              position='-20.0,0.0,0.0', range=30)

    ap2  = net.addAccessPoint('ap2', ssid='ap2-ssid', mode='g', channel='6',
                              mac='00:00:00:00:02:02',
                              position='20.0,0.0,0.0', range=30)

    net.setPropagationModel(model="logDistance", exp=3)
    net.configureWifiNodes()
    net.addLink(ap1, ap2)          # AP'ler kablolu bağlı → sta2 her AP üzerinden erişilebilir
    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # Mobility
    sta1.coord = build_coords()
    net.startMobility(time=0, mob_rep=1, reverse=False)
    net.mobility(sta1, 'start', time=1)
    net.mobility(sta1, 'stop',  time=111)
    net.stopMobility(time=9999)

    info("*** Ag build ediliyor\n")
    net.build()
    c0.start(); ap1.start([c0]); ap2.start([c0])

    stop_evt = threading.Event()
    Thread(target=ap_monitor,   args=(sta1, stop_evt), daemon=True).start()
    Thread(target=ping_monitor, args=(sta1, stop_evt), daemon=True).start()

    CLI(net)
    stop_evt.set()
    net.stop()

setLogLevel('info')
topology()

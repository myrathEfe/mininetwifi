from mininet.node import Controller
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference
from threading import Thread
import threading
import time
import re
import subprocess


print_lock = threading.Lock()

shared_state = {
    "ssid": "unknown",
    "ap":   "unknown",
    "x":    -10.0,
}


# ─────────────────────────────────────────────
#  STAGE HESAPLAMA
# ─────────────────────────────────────────────
def get_stage(t):
    if   t <  10: return "1->2 hareket"
    elif t <  20: return "2. noktada bekleme"
    elif t <  30: return "2->3 hareket"
    elif t <  40: return "3. noktada bekleme"
    elif t <  50: return "3->4 hareket"
    elif t <  70: return "4. noktada bekleme"
    elif t < 110: return "4->0 donus"
    else:         return "tamamlandi"


# ─────────────────────────────────────────────
#  110 SANİYELİK WAYPOINT LİSTESİ
# ─────────────────────────────────────────────
def build_waypoints():
    pts = []
    # Adım 1:  -10 →  0   (10s hareket)
    for i in range(1, 11):  pts.append(-10.0 + i * 1.0)
    # Adım 2:   0 sabit   (10s bekleme)
    for _ in range(10):     pts.append(0.0)
    # Adım 3:   0 →  10   (10s hareket)
    for i in range(1, 11):  pts.append(0.0  + i * 1.0)
    # Adım 4:  10 sabit   (10s bekleme)
    for _ in range(10):     pts.append(10.0)
    # Adım 5:  10 →  20   (10s hareket)
    for i in range(1, 11):  pts.append(10.0 + i * 1.0)
    # Adım 6:  20 sabit   (20s bekleme)
    for _ in range(20):     pts.append(20.0)
    # Adım 7:  20 → -20   (40s hareket)
    for i in range(1, 41):  pts.append(20.0 - i * 1.0)
    assert len(pts) == 110, f"BUG: {len(pts)} eleman"
    return pts


# ─────────────────────────────────────────────
#  MOBİLİTY THREAD  —  params['position'] ile konum set
#  (matplotlib ana loop'una dokunmaz, RuntimeError olmaz)
# ─────────────────────────────────────────────
def mobility_driver_thread(sta1, waypoints, stop_event):
    sep = "─" * 72
    with print_lock:
        print(f"\n{sep}")
        print("  MOBİLİTY BAŞLADI")
        print(f"{sep}\n")

    for t, x in enumerate(waypoints):
        if stop_event.is_set():
            break

        # GUI'ya dokunmadan sadece position datasını güncelle
        sta1.params['position'] = [x, 0.0, 0.0]
        shared_state["x"] = x

        time.sleep(1)

    with print_lock:
        sep = "─" * 72
        print(f"\n{sep}")
        print("  MOBİLİTY TAMAMLANDI")
        print(f"{sep}\n")


# ─────────────────────────────────────────────
#  ROAMING THREAD
# ─────────────────────────────────────────────
def roaming_thread(sta1, stop_event):
    sep = "─" * 72
    with print_lock:
        print(f"\n{sep}")
        print("  AP BAĞLANTI TAKİBİ BAŞLADI")
        print(f"{sep}\n")

    t = 0
    last_ap = None

    while not stop_event.is_set() and t <= 110:
        try:
            x = shared_state.get("x", -10.0)

            target_ssid = 'ap1-ssid' if x < 0 else 'ap2-ssid'
            target_ap   = 'AP1'      if x < 0 else 'AP2'

            raw = sta1.cmd('iw dev sta1-wlan0 link | grep SSID').strip()
            current_ssid = raw.replace('SSID:', '').strip() if 'SSID' in raw else 'disconnected'

            # AP geçişi gerekiyor mu?
            if current_ssid != target_ssid:
                old_ap = shared_state.get("ap", "?")
                sta1.cmd('iw dev sta1-wlan0 disconnect')
                time.sleep(0.3)
                sta1.cmd(f'iw dev sta1-wlan0 connect {target_ssid}')
                current_ssid = target_ssid

                with print_lock:
                    print(f"  ┌{'─'*68}┐")
                    print(f"  │  🔄  ROAMING  t={t:03d}s")
                    print(f"  │  {old_ap}  ──►  {target_ap}")
                    print(f"  │  Konum : x={x:.2f}   Yeni SSID: {current_ssid}")
                    print(f"  └{'─'*68}┘\n")

            shared_state["ssid"] = current_ssid
            shared_state["ap"]   = target_ap

            if last_ap is None:
                last_ap = target_ap
                with print_lock:
                    print(f"  [BAŞLANGIÇ-AP]  ap={target_ap}  ssid={current_ssid}  x={x:.2f}\n")

        except Exception as e:
            with print_lock:
                print(f"  [AP-HATA] t={t:03d}s  →  {e}")

        t += 1
        time.sleep(1)

    with print_lock:
        sep = "─" * 72
        print(f"\n{sep}")
        print("  AP BAĞLANTI TAKİBİ BİTTİ")
        print(f"{sep}\n")


# ─────────────────────────────────────────────
#  PING THREAD
# ─────────────────────────────────────────────
def ping_monitor_thread(sta1):
    sep = "═" * 72
    with print_lock:
        print(f"\n{sep}")
        print("  STA1 → STA2  CANLI PING ÖLÇÜMÜ BAŞLADI")
        print(f"  SUCCESS = paket iletildi  |  LOSS = paket kaybi")
        print(f"{sep}\n")

    # Başlık satırı
    with print_lock:
        print(
            f"  {'t':>4}  "
            f"{'STAGE':<22}  "
            f"{'X':>6}  "
            f"{'AP':<3}  "
            f"{'SSID':<10}  "
            f"{'SONUÇ':<8}  "
            f"{'GECİKME':>10}"
        )
        print(f"  {'─'*4}  {'─'*22}  {'─'*6}  {'─'*3}  {'─'*10}  {'─'*8}  {'─'*10}")

    stage_stats = {}
    ap_stats    = {}

    for t in range(110):
        stage = get_stage(t)
        ap    = shared_state.get("ap",   "?")
        ssid  = shared_state.get("ssid", "?")
        x     = shared_state.get("x",    0.0)

        stage_stats.setdefault(stage, {"sent": 0, "recv": 0, "delays": []})
        ap_stats.setdefault(ap,       {"sent": 0, "recv": 0, "delays": []})

        stage_stats[stage]["sent"] += 1
        ap_stats[ap]["sent"]       += 1

        proc = sta1.popen(
            "ping -c 1 -W 1 10.0.0.2",
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
        try:
            out, _ = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            out = ""

        m = re.search(r'time=([\d.]+)\s*ms', out)

        if m:
            delay = float(m.group(1))
            stage_stats[stage]["recv"]      += 1
            stage_stats[stage]["delays"].append(delay)
            ap_stats[ap]["recv"]            += 1
            ap_stats[ap]["delays"].append(delay)
            sonuc   = "✓ SUCCESS"
            gecikme = f"{delay:8.3f} ms"
        else:
            sonuc   = "✗ LOSS   "
            gecikme = "       —"

        with print_lock:
            print(
                f"  {t:>4}s "
                f"  {stage:<22}"
                f"  {x:>6.2f}"
                f"  {ap:<3}"
                f"  {ssid:<10}"
                f"  {sonuc:<8}"
                f"  {gecikme}"
            )

        time.sleep(1)

    # ── ÖZET ──────────────────────────────────
    with print_lock:
        sep = "═" * 72
        print(f"\n{sep}")
        print("  STAGE BAZLI ÖZET")
        print(f"  {'─'*70}")
        print(
            f"  {'STAGE':<22}  {'GÖNDER':>6}  {'ALINDI':>6}  {'KAYIP':>5}  "
            f"{'KAYIP%':>7}  {'ORT ms':>8}  {'MIN ms':>8}  {'MAX ms':>8}"
        )
        print(f"  {'─'*70}")
        for stage, s in stage_stats.items():
            sent, recv = s["sent"], s["recv"]
            lost = sent - recv
            pct  = lost / sent * 100 if sent else 0
            avg  = sum(s["delays"]) / len(s["delays"]) if s["delays"] else 0
            mn   = min(s["delays"]) if s["delays"] else 0
            mx   = max(s["delays"]) if s["delays"] else 0
            print(
                f"  {stage:<22}  {sent:>6}  {recv:>6}  {lost:>5}  "
                f"{pct:>6.1f}%  {avg:>8.3f}  {mn:>8.3f}  {mx:>8.3f}"
            )

        print(f"\n{sep}")
        print("  AP BAZLI ÖZET")
        print(f"  {'─'*70}")
        print(
            f"  {'AP':<7}  {'GÖNDER':>6}  {'ALINDI':>6}  {'KAYIP':>5}  "
            f"{'KAYIP%':>7}  {'ORT ms':>8}  {'MIN ms':>8}  {'MAX ms':>8}"
        )
        print(f"  {'─'*70}")
        for ap, s in ap_stats.items():
            sent, recv = s["sent"], s["recv"]
            lost = sent - recv
            pct  = lost / sent * 100 if sent else 0
            avg  = sum(s["delays"]) / len(s["delays"]) if s["delays"] else 0
            mn   = min(s["delays"]) if s["delays"] else 0
            mx   = max(s["delays"]) if s["delays"] else 0
            print(
                f"  {ap:<7}  {sent:>6}  {recv:>6}  {lost:>5}  "
                f"{pct:>6.1f}%  {avg:>8.3f}  {mn:>8.3f}  {mx:>8.3f}"
            )

        print(f"\n{sep}")
        print("  PING ÖLÇÜMÜ TAMAMLANDI")
        print(f"{sep}\n")


# ─────────────────────────────────────────────
#  TOPOLOJI
# ─────────────────────────────────────────────
def topology():
    net = Mininet_wifi(
        controller=Controller,
        link=wmediumd,
        wmediumd_mode=interference
    )

    info("*** Dugumler ekleniyor...\n")
    c0 = net.addController('c0')

    sta1 = net.addStation('sta1', ip='10.0.0.1/8', mac='00:00:00:00:00:01',
                          position='-10.0,0.0,0.0', range=5)
    sta2 = net.addStation('sta2', ip='10.0.0.2/8', mac='00:00:00:00:00:02',
                          position='-20.0,5.0,0.0', range=5)
    sta3 = net.addStation('sta3', ip='10.0.0.3/8', mac='00:00:00:00:00:03',
                          position='20.0,10.0,0.0', range=5)
    sta4 = net.addStation('sta4', ip='10.0.0.4/8', mac='00:00:00:00:00:04',
                          position='20.0,-10.0,0.0', range=5)

    ap1 = net.addAccessPoint('ap1', ssid='ap1-ssid', mode='g', channel='1',
                             mac='00:00:00:00:01:01',
                             position='-20.0,0.0,0.0', range=30)
    ap2 = net.addAccessPoint('ap2', ssid='ap2-ssid', mode='g', channel='6',
                             mac='00:00:00:00:02:02',
                             position='20.0,0.0,0.0',  range=30)

    info("*** Propagation modeli ayarlaniyor...\n")
    net.setPropagationModel(model="logDistance", exp=3)

    info("*** Wifi dugumleri configure ediliyor...\n")
    net.configureWifiNodes()

    net.addLink(ap1, ap2)

    # plotGraph KALDIRILDI — setPosition olmadan matplotlib çakışması olmaz

    # Mobility motoru sadece başlatılıp durdurulur; gerçek hareketi thread yapar
    net.startMobility(time=0, mob_rep=1, reverse=False)
    net.stopMobility(time=9999)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    waypoints  = build_waypoints()
    stop_event = threading.Event()

    Thread(target=mobility_driver_thread, args=(sta1, waypoints, stop_event), daemon=True).start()
    Thread(target=roaming_thread,         args=(sta1, stop_event),            daemon=True).start()
    Thread(target=ping_monitor_thread,    args=(sta1,),                       daemon=True).start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel('info')
topology()

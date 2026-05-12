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
    "ap": "unknown",
    "x": 0.0,
}


def get_stage_by_time(t):
    if 0 <= t < 10:
        return "1->2 hareket"
    elif 10 <= t < 20:
        return "2. noktada bekleme"
    elif 20 <= t < 30:
        return "2->3 hareket"
    elif 30 <= t < 40:
        return "3. noktada bekleme"
    elif 40 <= t < 50:
        return "3->4 hareket"
    elif 50 <= t < 70:
        return "4. noktada bekleme"
    elif 70 <= t < 110:
        return "4->0 donus"
    else:
        return "senaryo tamamlandi"


def build_waypoints():
    """
    110 saniyelik koordinat listesi üret.
    Her eleman (x, y, z) tuple'ı, 1 saniyeye karşılık gelir.

    Adım 1: t=0-9   Nokta1(-10) -> Nokta2(0)    10s hareket
    Adım 2: t=10-19 Nokta2(0)   sabit            10s bekleme
    Adım 3: t=20-29 Nokta2(0)  -> Nokta3(10)    10s hareket
    Adım 4: t=30-39 Nokta3(10)  sabit            10s bekleme
    Adım 5: t=40-49 Nokta3(10) -> Nokta4(20)    10s hareket
    Adım 6: t=50-69 Nokta4(20)  sabit            20s bekleme
    Adım 7: t=70-109 Nokta4(20) -> Nokta0(-20)  40s hareket
    """
    pts = []

    # Adım 1: -10 → 0 (10 adım)
    for i in range(1, 11):
        pts.append((-10.0 + i * 1.0, 0.0, 0.0))

    # Adım 2: 0'da dur (10 adım)
    for _ in range(10):
        pts.append((0.0, 0.0, 0.0))

    # Adım 3: 0 → 10 (10 adım)
    for i in range(1, 11):
        pts.append((0.0 + i * 1.0, 0.0, 0.0))

    # Adım 4: 10'da dur (10 adım)
    for _ in range(10):
        pts.append((10.0, 0.0, 0.0))

    # Adım 5: 10 → 20 (10 adım)
    for i in range(1, 11):
        pts.append((10.0 + i * 1.0, 0.0, 0.0))

    # Adım 6: 20'de dur (20 adım)
    for _ in range(20):
        pts.append((20.0, 0.0, 0.0))

    # Adım 7: 20 → -20 (40 adım)
    for i in range(1, 41):
        pts.append((20.0 - i * 1.0, 0.0, 0.0))

    assert len(pts) == 110, f"BUG: {len(pts)} eleman, 110 olmali"
    return pts


def mobility_driver_thread(sta1, waypoints, stop_event):
    """
    Mobility motoruna güvenmek yerine konumu elle set eder.
    Her saniye bir sonraki waypoint'e atlar.
    """
    with print_lock:
        print("\n[MOBILITY] Hareket senaryosu basladi.\n")

    for t, (x, y, z) in enumerate(waypoints):
        if stop_event.is_set():
            break

        # Konumu doğrudan set et
        sta1.setPosition(f'{x:.4f},{y:.4f},{z:.4f}')

        shared_state["x"] = x

        with print_lock:
            stage = get_stage_by_time(t)
            print(f"[MOV] t={t:03d}s | stage={stage:<20} | pos=({x:.2f},{y:.2f},{z:.2f})")

        time.sleep(1)

    with print_lock:
        print("\n[MOBILITY] Hareket senaryosu tamamlandi.\n")


def roaming_thread(sta1, stop_event):
    t = 0
    last_ap = None

    with print_lock:
        print("\n========== AP BAGLANTI TAKIBI BASLADI ==========\n")

    while not stop_event.is_set() and t <= 110:
        try:
            x = shared_state.get("x", 0.0)

            target_ssid = 'ap1-ssid' if x < 0 else 'ap2-ssid'
            target_ap = 'AP1' if x < 0 else 'AP2'

            current_ssid_raw = sta1.cmd('iw dev sta1-wlan0 link | grep SSID').strip()
            current_ssid = current_ssid_raw.replace('SSID:', '').strip() \
                if 'SSID' in current_ssid_raw else 'disconnected'

            if current_ssid != target_ssid:
                old_ap = shared_state.get("ap", "unknown")
                sta1.cmd('iw dev sta1-wlan0 disconnect')
                time.sleep(0.3)
                sta1.cmd(f'iw dev sta1-wlan0 connect {target_ssid}')
                current_ssid = target_ssid

                with print_lock:
                    print(
                        f"\n[ROAMING] time={t:03d}s | "
                        f"{old_ap} -> {target_ap} | "
                        f"pos=({x:.2f},0,0) | "
                        f"new_ssid={current_ssid}\n"
                    )

            shared_state["ssid"] = current_ssid
            shared_state["ap"] = target_ap

            if last_ap is None:
                last_ap = target_ap
                with print_lock:
                    print(
                        f"[START-AP] time={t:03d}s | "
                        f"ap={target_ap} | ssid={current_ssid} | "
                        f"pos=({x:.2f},0,0)"
                    )

        except Exception as e:
            with print_lock:
                print(f"[AP-ERROR] time={t:03d}s | ERROR={str(e)}")

        t += 1
        time.sleep(1)

    with print_lock:
        print("\n========== AP BAGLANTI TAKIBI BITTI ==========\n")


def ping_monitor_thread(sta1):
    with print_lock:
        print("\n========== STA1 - STA2 CANLI PING BASLADI ==========\n")

    stage_stats = {}
    ap_stats = {}

    for t in range(110):
        stage = get_stage_by_time(t)
        ap    = shared_state.get("ap",   "unknown")
        ssid  = shared_state.get("ssid", "unknown")
        x     = shared_state.get("x",    0.0)

        stage_stats.setdefault(stage, {"sent": 0, "received": 0, "delays": []})
        ap_stats.setdefault(ap,       {"sent": 0, "received": 0, "delays": []})

        stage_stats[stage]["sent"] += 1
        ap_stats[ap]["sent"]       += 1

        process = sta1.popen(
            "ping -c 1 -W 1 10.0.0.2",
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
        try:
            output, _ = process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            output = ""

        delay_match = re.search(r'time=([\d.]+)\s*ms', output)

        if delay_match:
            delay = float(delay_match.group(1))
            stage_stats[stage]["received"] += 1
            stage_stats[stage]["delays"].append(delay)
            ap_stats[ap]["received"]       += 1
            ap_stats[ap]["delays"].append(delay)

            with print_lock:
                print(
                    f"[PING] t={t:03d}s | stage={stage:<20} | "
                    f"x={x:6.2f} | ap={ap:<3} | ssid={ssid:<9} | "
                    f"SUCCESS | delay={delay:.3f} ms"
                )
        else:
            with print_lock:
                print(
                    f"[PING] t={t:03d}s | stage={stage:<20} | "
                    f"x={x:6.2f} | ap={ap:<3} | ssid={ssid:<9} | "
                    f"LOSS"
                )

        time.sleep(1)

    # Özet
    with print_lock:
        print("\n========== STAGE BAZLI OZET ==========\n")
        for stage, s in stage_stats.items():
            sent, recv = s["sent"], s["received"]
            lost = sent - recv
            loss_pct = (lost / sent * 100) if sent else 0
            avg = sum(s["delays"]) / len(s["delays"]) if s["delays"] else 0
            mn  = min(s["delays"]) if s["delays"] else 0
            mx  = max(s["delays"]) if s["delays"] else 0
            print(
                f"[STAGE] {stage:<20} | sent={sent} recv={recv} lost={lost} "
                f"loss={loss_pct:.1f}% | avg={avg:.3f}ms min={mn:.3f}ms max={mx:.3f}ms"
            )

        print("\n========== AP BAZLI OZET ==========\n")
        for ap, s in ap_stats.items():
            sent, recv = s["sent"], s["received"]
            lost = sent - recv
            loss_pct = (lost / sent * 100) if sent else 0
            avg = sum(s["delays"]) / len(s["delays"]) if s["delays"] else 0
            mn  = min(s["delays"]) if s["delays"] else 0
            mx  = max(s["delays"]) if s["delays"] else 0
            print(
                f"[AP] {ap:<7} | sent={sent} recv={recv} lost={lost} "
                f"loss={loss_pct:.1f}% | avg={avg:.3f}ms min={mn:.3f}ms max={mx:.3f}ms"
            )

        print("\n========== PING OLCUMU BITTI ==========\n")


def topology():
    net = Mininet_wifi(
        controller=Controller,
        link=wmediumd,
        wmediumd_mode=interference
    )

    info("*** Dugumler ekleniyor...\n")
    c0 = net.addController('c0')

    sta1 = net.addStation(
        'sta1', ip='10.0.0.1/8', mac='00:00:00:00:00:01',
        position='-10.0,0.0,0.0', range=5
    )
    sta2 = net.addStation(
        'sta2', ip='10.0.0.2/8', mac='00:00:00:00:00:02',
        position='-20.0,5.0,0.0', range=5
    )
    sta3 = net.addStation(
        'sta3', ip='10.0.0.3/8', mac='00:00:00:00:00:03',
        position='20.0,10.0,0.0', range=5
    )
    sta4 = net.addStation(
        'sta4', ip='10.0.0.4/8', mac='00:00:00:00:00:04',
        position='20.0,-10.0,0.0', range=5
    )

    ap1 = net.addAccessPoint(
        'ap1', ssid='ap1-ssid', mode='g', channel='1',
        mac='00:00:00:00:01:01', position='-20.0,0.0,0.0', range=30
    )
    ap2 = net.addAccessPoint(
        'ap2', ssid='ap2-ssid', mode='g', channel='6',
        mac='00:00:00:00:02:02', position='20.0,0.0,0.0', range=30
    )

    info("*** Propagation modeli ayarlaniyor...\n")
    net.setPropagationModel(model="logDistance", exp=3)

    info("*** Wifi dugumleri configure ediliyor...\n")
    net.configureWifiNodes()

    net.addLink(ap1, ap2)
    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # Mobility motorunu SADECE grafiği güncel tutmak için minimal başlat.
    # Gerçek hareketi mobility_driver_thread halleder.
    net.startMobility(time=0, mob_rep=1, reverse=False)
    net.stopMobility(time=9999)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Waypoint listesi hazirlaniyor...\n")
    waypoints = build_waypoints()

    stop_event = threading.Event()

    mov_thread = Thread(
        target=mobility_driver_thread,
        args=(sta1, waypoints, stop_event),
        daemon=True
    )
    ap_thread = Thread(
        target=roaming_thread,
        args=(sta1, stop_event),
        daemon=True
    )
    ping_thread = Thread(
        target=ping_monitor_thread,
        args=(sta1,),
        daemon=True
    )

    mov_thread.start()
    ap_thread.start()
    ping_thread.start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)   # CLI hemen açılır; thread'ler arka planda çalışmaya devam eder

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel('info')
topology()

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


def roaming_thread(sta1, stop_event):
    t = 0
    last_ap = None

    with print_lock:
        print("\n========== AP BAGLANTI TAKIBI BASLADI ==========")
        print("AP bilgisi sadece baslangicta ve AP degisimi olunca yazdirilir.\n")

    while not stop_event.is_set() and t <= 110:
        try:
            pos = sta1.position
            x = float(pos[0])

            target_ssid = 'ap1-ssid' if x < 0 else 'ap2-ssid'
            target_ap = 'AP1' if x < 0 else 'AP2'

            current_ssid_raw = sta1.cmd('iw dev sta1-wlan0 link | grep SSID').strip()
            current_ssid = current_ssid_raw.replace('SSID:', '').strip() if 'SSID' in current_ssid_raw else 'disconnected'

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
            shared_state["x"] = x

            if last_ap is None:
                last_ap = target_ap
                with print_lock:
                    print(
                        f"[START-AP] time={t:03d}s | "
                        f"ap={target_ap} | "
                        f"ssid={current_ssid} | "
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
        print("\n========== STA1 - STA2 CANLI PING OLCUMU BASLADI ==========")
        print("Her [PING] SUCCESS satiri sta1 ile sta2'nin iletisimde oldugunu gosterir.")
        print("delay=... ms gecikme bilgisidir.")
        print("LOSS satiri paket kaybi oldugunu gosterir.")
        print("En sonda stage bazli ve AP bazli ozet verilir.\n")

    stage_stats = {}
    ap_stats = {}

    for t in range(110):
        stage = get_stage_by_time(t)
        ap = shared_state.get("ap", "unknown")
        ssid = shared_state.get("ssid", "unknown")
        x = shared_state.get("x", 0.0)

        if stage not in stage_stats:
            stage_stats[stage] = {"sent": 0, "received": 0, "delays": []}

        if ap not in ap_stats:
            ap_stats[ap] = {"sent": 0, "received": 0, "delays": []}

        stage_stats[stage]["sent"] += 1
        ap_stats[ap]["sent"] += 1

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

            ap_stats[ap]["received"] += 1
            ap_stats[ap]["delays"].append(delay)

            with print_lock:
                print(
                    f"[PING] t={t:03d}s | "
                    f"stage={stage:<20} | "
                    f"x={x:6.2f} | "
                    f"ap={ap:<3} | "
                    f"ssid={ssid:<9} | "
                    f"SUCCESS | "
                    f"delay={delay:.3f} ms | "
                    f"sta1->sta2 VAR"
                )

        else:
            with print_lock:
                print(
                    f"[PING] t={t:03d}s | "
                    f"stage={stage:<20} | "
                    f"x={x:6.2f} | "
                    f"ap={ap:<3} | "
                    f"ssid={ssid:<9} | "
                    f"LOSS    | "
                    f"sta1->sta2 PAKET KAYBI"
                )

        time.sleep(1)

    with print_lock:
        print("\n========== STAGE BAZLI PING OZETI ==========\n")

        for stage, stat in stage_stats.items():
            sent = stat["sent"]
            received = stat["received"]
            lost = sent - received
            loss_percent = (lost / sent) * 100 if sent > 0 else 0

            if stat["delays"]:
                avg_delay = sum(stat["delays"]) / len(stat["delays"])
                min_delay = min(stat["delays"])
                max_delay = max(stat["delays"])
            else:
                avg_delay = 0
                min_delay = 0
                max_delay = 0

            print(
                f"[STAGE-SUMMARY] "
                f"stage={stage:<20} | "
                f"sent={sent:<3} | "
                f"received={received:<3} | "
                f"lost={lost:<3} | "
                f"packet_loss={loss_percent:6.2f}% | "
                f"delay_avg={avg_delay:8.3f} ms | "
                f"delay_min={min_delay:8.3f} ms | "
                f"delay_max={max_delay:8.3f} ms"
            )

        print("\n========== AP BAZLI PING OZETI ==========\n")

        for ap, stat in ap_stats.items():
            sent = stat["sent"]
            received = stat["received"]
            lost = sent - received
            loss_percent = (lost / sent) * 100 if sent > 0 else 0

            if stat["delays"]:
                avg_delay = sum(stat["delays"]) / len(stat["delays"])
                min_delay = min(stat["delays"])
                max_delay = max(stat["delays"])
            else:
                avg_delay = 0
                min_delay = 0
                max_delay = 0

            print(
                f"[AP-SUMMARY] "
                f"ap={ap:<7} | "
                f"sent={sent:<3} | "
                f"received={received:<3} | "
                f"lost={lost:<3} | "
                f"packet_loss={loss_percent:6.2f}% | "
                f"delay_avg={avg_delay:8.3f} ms | "
                f"delay_min={min_delay:8.3f} ms | "
                f"delay_max={max_delay:8.3f} ms"
            )

        print("\n========== STA1 - STA2 CANLI PING OLCUMU BITTI ==========\n")


def topology():
    net = Mininet_wifi(
        controller=Controller,
        link=wmediumd,
        wmediumd_mode=interference
    )

    info("*** Dugumler ekleniyor...\n")

    c0 = net.addController('c0')

    # ---------------------------------------------------------
    # Nokta koordinatları:
    #   Nokta 0: (-20, 0, 0)   <- AP1 yanı, dönüş hedefi
    #   Nokta 1: (-10, 0, 0)   <- başlangıç
    #   Nokta 2: (  0, 0, 0)   <- orta
    #   Nokta 3: ( 10, 0, 0)   <- AP sınırı
    #   Nokta 4: ( 20, 0, 0)   <- AP2 yanı
    # ---------------------------------------------------------

    sta1 = net.addStation(
        'sta1',
        ip='10.0.0.1/8',
        mac='00:00:00:00:00:01',
        position='-10.0,0.0,0.0',   # Nokta 1'de başlıyor
        range=5
    )

    sta2 = net.addStation(
        'sta2',
        ip='10.0.0.2/8',
        mac='00:00:00:00:00:02',
        position='-20.0,5.0,0.0',
        range=5
    )

    sta3 = net.addStation(
        'sta3',
        ip='10.0.0.3/8',
        mac='00:00:00:00:00:03',
        position='20.0,10.0,0.0',
        range=5
    )

    sta4 = net.addStation(
        'sta4',
        ip='10.0.0.4/8',
        mac='00:00:00:00:00:04',
        position='20.0,-10.0,0.0',
        range=5
    )

    ap1 = net.addAccessPoint(
        'ap1',
        ssid='ap1-ssid',
        mode='g',
        channel='1',
        mac='00:00:00:00:01:01',
        position='-20.0,0.0,0.0',
        range=30
    )

    ap2 = net.addAccessPoint(
        'ap2',
        ssid='ap2-ssid',
        mode='g',
        channel='6',
        mac='00:00:00:00:02:02',
        position='20.0,0.0,0.0',
        range=30
    )

    info("*** Propagation modeli ayarlaniyor...\n")
    net.setPropagationModel(model="logDistance", exp=3)

    info("*** Wifi dugumleri configure ediliyor...\n")
    net.configureWifiNodes()

    # AP1 ve AP2 kablolu olarak baglaniyor.
    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # ---------------------------------------------------------
    # MOBILITY SENARYOSU — net.mobility() ile waypoint zamanlaması
    #
    # Mininet-WiFi'de her net.mobility() çağrısı, istasyona
    # "time=X anında şu koordinata ulaşmış ol" der.
    # İki waypoint arası mesafe / süre = hız olarak hesaplanır
    # ve motor interpolasyon yapar.
    #
    # Bekleme = aynı koordinata iki farklı zaman damgası vermek.
    #   Örnek: t=10'da (0,0,0) ve t=20'de (0,0,0) → 10s sabit
    #
    # Zaman çizelgesi:
    #   t=  1 : Nokta 1 (-10,0,0)  — başlangıç
    #   t= 10 : Nokta 2 (  0,0,0)  — 10s'de vardı           [adım 1]
    #   t= 20 : Nokta 2 (  0,0,0)  — 10s bekledi            [adım 2]
    #   t= 30 : Nokta 3 ( 10,0,0)  — 10s'de vardı           [adım 3]
    #   t= 40 : Nokta 3 ( 10,0,0)  — 10s bekledi            [adım 4]
    #   t= 50 : Nokta 4 ( 20,0,0)  — 10s'de vardı           [adım 5]
    #   t= 70 : Nokta 4 ( 20,0,0)  — 20s bekledi            [adım 6]
    #   t=110 : Nokta 0 (-20,0,0)  — 40s'de döndü           [adım 7]
    # ---------------------------------------------------------

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)

    net.mobility(sta1, 'start', time=1,   position='-10.0,0.0,0.0')  # Nokta 1 — başlangıç
    net.mobility(sta1, 'start', time=10,  position='0.0,0.0,0.0')    # Nokta 2 — varış    [adım 1]
    net.mobility(sta1, 'start', time=20,  position='0.0,0.0,0.0')    # Nokta 2 — bekleme  [adım 2]
    net.mobility(sta1, 'start', time=30,  position='10.0,0.0,0.0')   # Nokta 3 — varış    [adım 3]
    net.mobility(sta1, 'start', time=40,  position='10.0,0.0,0.0')   # Nokta 3 — bekleme  [adım 4]
    net.mobility(sta1, 'start', time=50,  position='20.0,0.0,0.0')   # Nokta 4 — varış    [adım 5]
    net.mobility(sta1, 'start', time=70,  position='20.0,0.0,0.0')   # Nokta 4 — bekleme  [adım 6]
    net.mobility(sta1, 'start', time=110, position='-20.0,0.0,0.0')  # Nokta 0 — dönüş   [adım 7]

    net.mobility(sta1, 'stop', time=111)

    net.stopMobility(time=9999)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    stop_event = threading.Event()

    ap_thread = Thread(target=roaming_thread, args=(sta1, stop_event), daemon=True)
    ap_thread.start()

    ping_thread = Thread(target=ping_monitor_thread, args=(sta1,), daemon=True)
    ping_thread.start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel('info')
topology()

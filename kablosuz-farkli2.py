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
    "x": -10.0,
}


# ---------------------------------------------------------
# SENARYO ZAMAN CIZELGESI
#
# Noktalar:
# 0 -> -20, 0, 0   AP1 merkezi
# 1 -> -10, 0, 0
# 2 ->   0, 0, 0   AP1 ve AP2 ortak bolge merkezi
# 3 ->  10, 0, 0
# 4 ->  20, 0, 0   AP2 merkezi
#
# Senaryo:
# 0  - 10  sn : 1 -> 2 hareket
# 10 - 20  sn : 2. noktada bekleme
# 20 - 30  sn : 2 -> 3 hareket
# 30 - 40  sn : 3. noktada bekleme
# 40 - 50  sn : 3 -> 4 hareket
# 50 - 70  sn : 4. noktada bekleme
# 70 - 110 sn : 4 -> 0 donus
# ---------------------------------------------------------

TOTAL_TIME = 110


def get_stage_by_time(t):
    if 0 <= t < 10:
        return "1 -> 2 hareket"
    elif 10 <= t < 20:
        return "2. noktada bekleme"
    elif 20 <= t < 30:
        return "2 -> 3 hareket"
    elif 30 <= t < 40:
        return "3. noktada bekleme"
    elif 40 <= t < 50:
        return "3 -> 4 hareket"
    elif 50 <= t < 70:
        return "4. noktada bekleme"
    elif 70 <= t < 110:
        return "4 -> 0 donus"
    else:
        return "senaryo tamamlandi"


def roaming_thread(sta1, stop_event):
    t = 0
    last_ap = None

    with print_lock:
        print("\n========== AP BAGLANTI TAKIBI BASLADI ==========")
        print("AP bilgisi baslangicta ve AP degisimi olunca yazdirilir.")
        print("x < 0 iken AP1, x >= 0 iken AP2 hedef AP olarak secilir.\n")

    while not stop_event.is_set() and t <= TOTAL_TIME:
        try:
            pos = sta1.position
            x = float(pos[0])

            # Bu senaryoda roaming kararini x koordinatina gore manuel veriyoruz.
            # x < 0  -> AP1
            # x >= 0 -> AP2
            target_ssid = 'ap1-ssid' if x < 0 else 'ap2-ssid'
            target_ap = 'AP1' if x < 0 else 'AP2'

            current_ssid_raw = sta1.cmd(
                'iw dev sta1-wlan0 link | grep SSID'
            ).strip()

            if 'SSID' in current_ssid_raw:
                current_ssid = current_ssid_raw.replace('SSID:', '').strip()
            else:
                current_ssid = 'disconnected'

            # Eger mevcut SSID hedef SSID degilse roaming tetikle
            if current_ssid != target_ssid:
                old_ap = shared_state.get("ap", "unknown")

                sta1.cmd('iw dev sta1-wlan0 disconnect')
                time.sleep(0.3)
                sta1.cmd(f'iw dev sta1-wlan0 connect {target_ssid}')
                time.sleep(0.3)

                current_ssid_raw = sta1.cmd(
                    'iw dev sta1-wlan0 link | grep SSID'
                ).strip()

                if 'SSID' in current_ssid_raw:
                    current_ssid = current_ssid_raw.replace('SSID:', '').strip()
                else:
                    current_ssid = 'disconnected'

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

            elif last_ap != target_ap:
                last_ap = target_ap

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
        print("Roaming anlarinda kisa sureli paket kaybi gorulebilir.")
        print("En sonda stage bazli ve AP bazli ozet verilir.\n")

    stage_stats = {}
    ap_stats = {}

    for t in range(TOTAL_TIME):
        stage = get_stage_by_time(t)
        ap = shared_state.get("ap", "unknown")
        ssid = shared_state.get("ssid", "unknown")
        x = shared_state.get("x", 0.0)

        if stage not in stage_stats:
            stage_stats[stage] = {
                "sent": 0,
                "received": 0,
                "delays": []
            }

        if ap not in ap_stats:
            ap_stats[ap] = {
                "sent": 0,
                "received": 0,
                "delays": []
            }

        stage_stats[stage]["sent"] += 1
        ap_stats[ap]["sent"] += 1

        # sta1.cmd kullanmiyoruz.
        # sta1.popen ayri process actigi icin roaming_thread ile daha az cakisir.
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
                    f"ssid={ssid:<12} | "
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
                    f"ssid={ssid:<12} | "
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

    sta1 = net.addStation(
        'sta1',
        ip='10.0.0.1/8',
        mac='00:00:00:00:00:01',
        position='-10.0,0.0,0.0',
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
    # Boylece sta1 AP2'ye gecse bile sta2 ile haberlesebilir.
    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # ---------------------------------------------------------
    # MOBILITY ROTASI
    #
    # Durak noktaları:
    # 0 -> -20, 0, 0
    # 1 -> -10, 0, 0
    # 2 ->   0, 0, 0
    # 3 ->  10, 0, 0
    # 4 ->  20, 0, 0
    #
    # Istenen senaryo:
    # 1 -> 2, 10 sn
    # 2. noktada 10 sn bekle
    # 2 -> 3, 10 sn
    # 3. noktada 10 sn bekle
    # 3 -> 4, 10 sn
    # 4. noktada 20 sn bekle
    # 4 -> 0, 40 sn don
    #
    # Toplam sure: 110 sn
    # ---------------------------------------------------------

    sta1.coord = []

    def add_point(x, y=0.0, z=0.0):
        sta1.coord.append(f'{x:.4f},{y:.4f},{z:.4f}')

    def wait_at(x, seconds):
        # Ayni koordinati art arda vermemek icin cok kucuk salinim kullaniyoruz.
        for i in range(seconds):
            if i % 2 == 0:
                add_point(x + 0.05, 0.0, 0.0)
            else:
                add_point(x - 0.05, 0.0, 0.0)

    def move_between(start_x, end_x, seconds):
        step = (end_x - start_x) / seconds
        for i in range(1, seconds + 1):
            add_point(start_x + step * i, 0.0, 0.0)

    # Adim 1: sta1, 1 numarali noktadan 2 numarali noktaya 10 saniyede gitsin.
    move_between(-10.0, 0.0, 10)

    # Adim 2: sta1, 2 numarali noktada 10 saniye beklesin.
    wait_at(0.0, 10)

    # Adim 3: sta1, 2 numarali noktadan 3 numarali noktaya 10 saniyede gitsin.
    move_between(0.0, 10.0, 10)

    # Adim 4: sta1, 3 numarali noktada 10 saniye beklesin.
    wait_at(10.0, 10)

    # Adim 5: sta1, 3 numarali noktadan 4 numarali noktaya 10 saniyede gitsin.
    move_between(10.0, 20.0, 10)

    # Adim 6: sta1, 4 numarali noktada 20 saniye beklesin.
    wait_at(20.0, 20)

    # Adim 7: sta1, 4 numarali noktadan 0 numarali noktaya 40 saniyede gitsin.
    move_between(20.0, -20.0, 40)

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)

    # sta1 baslangicta zaten -10,0,0 konumunda.
    # Hareket 1. saniyede baslatiliyor.
    net.mobility(sta1, 'start', time=1)

    # Toplam rota 110 sn oldugu icin stop 111 verildi.
    net.mobility(sta1, 'stop', time=111)

    # Mobility motoru dursa bile CLI kullanilabilsin diye uzun tutuldu.
    net.stopMobility(time=9999)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    stop_event = threading.Event()

    ap_thread = Thread(
        target=roaming_thread,
        args=(sta1, stop_event),
        daemon=True
    )
    ap_thread.start()

    ping_thread = Thread(
        target=ping_monitor_thread,
        args=(sta1,),
        daemon=True
    )
    ping_thread.start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel('info')
topology()

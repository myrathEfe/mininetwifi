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


shared_state = {
    "ssid": "unknown",
    "ap": "unknown",
    "x": 0.0,
}


def get_stage_by_time(t):
    if 0 <= t < 10:
        return "1. noktada bekleme"
    elif 10 <= t < 20:
        return "1 -> 2 hareket"
    elif 20 <= t < 30:
        return "2. noktada bekleme"
    elif 30 <= t < 40:
        return "2 -> 3 hareket"
    elif 40 <= t < 50:
        return "3. noktada bekleme"
    elif 50 <= t < 60:
        return "3 -> 4 hareket"
    elif 60 <= t < 80:
        return "4. noktada bekleme"
    elif 80 <= t < 120:
        return "4 -> 0 donus"
    else:
        return "senaryo tamamlandi"


def roaming_thread(sta1, stop_event):
    t = 0

    print("\n========== AP BAGLANTI TAKIBI BASLADI ==========\n")

    while not stop_event.is_set() and t <= 120:
        try:
            pos = sta1.position
            x = float(pos[0])

            target_ssid = 'ap1-ssid' if x < 0 else 'ap2-ssid'
            target_ap = 'AP1' if x < 0 else 'AP2'

            current_ssid_raw = sta1.cmd('iw dev sta1-wlan0 link | grep SSID').strip()
            current_ssid = current_ssid_raw.replace('SSID:', '').strip() if 'SSID' in current_ssid_raw else 'disconnected'

            if current_ssid != target_ssid:
                sta1.cmd('iw dev sta1-wlan0 disconnect')
                time.sleep(0.3)
                sta1.cmd(f'iw dev sta1-wlan0 connect {target_ssid}')
                current_ssid = target_ssid

            shared_state["ssid"] = current_ssid
            shared_state["ap"] = target_ap
            shared_state["x"] = x

            stage = get_stage_by_time(t)

            print(
                f"[AP-LOG] time={t:03d}s | "
                f"stage={stage} | "
                f"pos=({x:.2f},0,0) | "
                f"target={target_ap} | "
                f"ssid={current_ssid}"
            )

        except Exception as e:
            print(f"[AP-LOG] time={t:03d}s | ERROR={str(e)}")

        t += 1
        time.sleep(1)

    print("\n========== AP BAGLANTI TAKIBI BITTI ==========\n")


def ping_monitor_thread(sta1):
    print("\n========== STA1 - STA2 CANLI PING OLCUMU BASLADI ==========\n")
    print("Her satirda sta1 -> sta2 ping atilir.")
    print("reply varsa sta1 ile sta2 iletisimdedir.")
    print("delay=... ms gecikme bilgisidir.")
    print("loss yuzdesi en sonda ozet olarak verilir.\n")

    stage_stats = {}
    ap_stats = {}

    for t in range(120):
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

        # sta1.cmd kullanmıyoruz.
        # sta1.popen ayrı process açtığı için AP thread ile çakışmaz.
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

            print(
                f"[PING] time={t:03d}s | "
                f"stage={stage} | "
                f"pos=({x:.2f},0,0) | "
                f"ap={ap} | "
                f"ssid={ssid} | "
                f"STATUS=SUCCESS | "
                f"delay={delay:.3f} ms | "
                f"sta1 -> sta2 iletisim VAR"
            )

        else:
            print(
                f"[PING] time={t:03d}s | "
                f"stage={stage} | "
                f"pos=({x:.2f},0,0) | "
                f"ap={ap} | "
                f"ssid={ssid} | "
                f"STATUS=LOSS | "
                f"sta1 -> sta2 paket kaybi"
            )

        time.sleep(1)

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
            f"[STAGE-SUMMARY] stage={stage} | "
            f"sent={sent} | received={received} | lost={lost} | "
            f"packet_loss={loss_percent:.2f}% | "
            f"delay_avg={avg_delay:.3f} ms | "
            f"delay_min={min_delay:.3f} ms | "
            f"delay_max={max_delay:.3f} ms"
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
            f"[AP-SUMMARY] ap={ap} | "
            f"sent={sent} | received={received} | lost={lost} | "
            f"packet_loss={loss_percent:.2f}% | "
            f"delay_avg={avg_delay:.3f} ms | "
            f"delay_min={min_delay:.3f} ms | "
            f"delay_max={max_delay:.3f} ms"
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

    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    sta1.coord = []

    def add_point(x, y=0.0, z=0.0):
        sta1.coord.append(f'{x:.4f},{y:.4f},{z:.4f}')

    def wait_at(x, seconds):
        for i in range(seconds):
            if i % 2 == 0:
                add_point(x + 0.05, 0.0, 0.0)
            else:
                add_point(x - 0.05, 0.0, 0.0)

    def move_between(start_x, end_x, seconds):
        step = (end_x - start_x) / seconds
        for i in range(1, seconds + 1):
            add_point(start_x + step * i, 0.0, 0.0)

    # 1. noktada 10 sn bekleme
    wait_at(-10.0, 10)

    # 1 -> 2, 10 sn
    move_between(-10.0, 0.0, 10)

    # 2. noktada 10 sn bekleme
    wait_at(0.0, 10)

    # 2 -> 3, 10 sn
    move_between(0.0, 10.0, 10)

    # 3. noktada 10 sn bekleme
    wait_at(10.0, 10)

    # 3 -> 4, 10 sn
    move_between(10.0, 20.0, 10)

    # 4. noktada 20 sn bekleme
    wait_at(20.0, 20)

    # 4 -> 0, 40 sn durmadan donus
    move_between(20.0, -20.0, 40)

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)
    net.mobility(sta1, 'start', time=1)
    net.mobility(sta1, 'stop', time=121)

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

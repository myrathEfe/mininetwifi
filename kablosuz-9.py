from mininet.node import Controller
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference
from threading import Thread
import threading
import time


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
    elif 80 <= t <= 120:
        return "4 -> 0 donus"
    else:
        return "senaryo disi"


def roaming_thread(sta1, stop_event):
    t = 0

    print("\n========== AP BAGLANTI TAKIBI BASLADI ==========\n")

    while not stop_event.is_set():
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


def stage_ping_printer(sta1):
    stages = [
        ("1. noktada bekleme", 10),
        ("1 -> 2 hareket", 10),
        ("2. noktada bekleme", 10),
        ("2 -> 3 hareket", 10),
        ("3. noktada bekleme", 10),
        ("3 -> 4 hareket", 10),
        ("4. noktada bekleme", 20),
        ("4 -> 0 donus", 40),
    ]

    print("\n========== STA1 - STA2 PING OLCUMU BASLADI ==========\n")
    print("Her asamada sta1 -> sta2 ping testi yapilir.")
    print("time=... ms degeri delay/gecikme bilgisidir.")
    print("packet loss satiri paket kaybi bilgisidir.\n")

    for index, (stage_name, duration) in enumerate(stages, start=1):
        pos = sta1.position

        ssid_raw = sta1.cmd("iw dev sta1-wlan0 link | grep SSID").strip()
        ssid = ssid_raw.replace("SSID:", "").strip() if "SSID" in ssid_raw else "disconnected"

        print("\n--------------------------------------------------")
        print(f"ASAMA {index}: {stage_name}")
        print(f"SURE: {duration} saniye")
        print(f"BASLANGIC KONUMU: {pos}")
        print(f"BAGLI SSID: {ssid}")
        print("PING TESTI BASLIYOR...")
        print("--------------------------------------------------\n")

        output = sta1.cmd(f'ping -q -i 1 -c {duration} 10.0.0.2 2>&1')

        print(output)

        loss_line = ""
        rtt_line = ""

        for line in output.splitlines():
            if "packet loss" in line:
                loss_line = line
            if "rtt" in line or "round-trip" in line:
                rtt_line = line

        print(">>> ASAMA OZETI")
        print(f">>> Asama: {stage_name}")
        print(f">>> SSID: {ssid}")
        print(f">>> Packet Loss: {loss_line}")
        print(f">>> Delay/RTT: {rtt_line}")
        print("--------------------------------------------------")

    print("\n========== STA1 - STA2 PING OLCUMU BITTI ==========\n")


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

    # AP1 ve AP2 kablolu baglaniyor.
    # Boylece sta1 AP2'ye gecse bile sta2 ile haberlesebilir.
    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # ---------------------------------------------------------
    # MOBILITY ROTASI
    # Her saniye 1 koordinat noktasi eklenir.
    # Bekleme anlarinda 0.05 metrelik gidis-gelis yapilir.
    # Bu sayede ayni koordinat art arda gelmez.
    # ---------------------------------------------------------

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

    # Toplam: 120 saniye

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)
    net.mobility(sta1, 'start', time=1)
    net.mobility(sta1, 'stop', time=121)

    # Mobility motoru dursa bile CLI kullanilabilsin diye uzun tutuldu.
    net.stopMobility(time=9999)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    stop_event = threading.Event()

    # AP baglanti takibi terminale canli yazdirilir.
    ap_thread = Thread(target=roaming_thread, args=(sta1, stop_event), daemon=True)
    ap_thread.start()

    # Her asama icin ping sonucu terminale yazdirilir.
    ping_thread = Thread(target=stage_ping_printer, args=(sta1,), daemon=True)
    ping_thread.start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel('info')
topology()

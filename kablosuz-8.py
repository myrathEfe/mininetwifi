from mininet.node import Controller
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference
from threading import Thread
import time


def roaming_thread(sta1, net, stop_event):
    log_file = open('/tmp/sta1_ap_connection_log.txt', 'w')
    t = 0
    while not stop_event.is_set():
        try:
            pos = sta1.position
            x = float(pos[0])
            target_ssid = 'ap1-ssid' if x < 0 else 'ap2-ssid'

            current_ssid_raw = sta1.cmd('iw dev sta1-wlan0 link | grep SSID').strip()
            current_ssid = current_ssid_raw.replace('SSID:', '').strip() if 'SSID' in current_ssid_raw else 'disconnected'

            if current_ssid != target_ssid:
                sta1.cmd('iw dev sta1-wlan0 disconnect')
                time.sleep(0.3)
                sta1.cmd(f'iw dev sta1-wlan0 connect {target_ssid}')

            stage = 'AP1_zone' if x < 0 else 'AP2_zone'
            log_file.write(f'time={t} pos=({x:.2f},0,0) stage={stage} target={target_ssid} current={current_ssid}\n')
            log_file.flush()
        except Exception as e:
            log_file.write(f'time={t} ERROR={str(e)}\n')
            log_file.flush()

        t += 1
        time.sleep(1)

    log_file.close()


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

    # ---------------------------------------------------------
    # MOBILITY ROTASI
    # Her saniye 1 koordinat noktası eklenir.
    # Bekleme anlarında 0.20 metrelik gidiş-geliş hareketi eklenir.
    # Bu sayede aynı koordinat art arda gelmez ve ValueError önlenir.
    # ---------------------------------------------------------

    sta1.coord = []

    def add_point(x, y=0.0, z=0.0):
        sta1.coord.append(f'{x:.4f},{y:.4f},{z:.4f}')

    def wait_at(x, seconds):
        # x ekseninde +0.05 / -0.05 metrelik salınım.
        # Görsel olarak sabit, ama art arda iki nokta hiç aynı olmaz.
        for i in range(seconds):
            if i % 2 == 0:
                add_point(x + 0.05, 0.0, 0.0)
            else:
                add_point(x - 0.05, 0.0, 0.0)

    def move_between(start_x, end_x, seconds):
        # i=1'den başlar; son wait_at noktası x±0.05 ile biter,
        # bu fonksiyonun ilk noktası start_x+step olur → çakışma yok.
        step = (end_x - start_x) / seconds
        for i in range(1, seconds + 1):
            add_point(start_x + step * i, 0.0, 0.0)

    # Senaryo:
    # Başlangıç: -10,0,0 (1. nokta) — 10 sn bekleme
    wait_at(-10.0, 10)

    # 1. nokta -> 2. nokta (-10 -> 0), 10 sn
    move_between(-10.0, 0.0, 10)

    # 2. noktada 10 sn bekleme
    wait_at(0.0, 10)

    # 2. nokta -> 3. nokta (0 -> 10), 10 sn
    move_between(0.0, 10.0, 10)

    # 3. noktada 10 sn bekleme
    wait_at(10.0, 10)

    # 3. nokta -> 4. nokta (10 -> 20), 10 sn
    move_between(10.0, 20.0, 10)

    # 4. noktada 20 sn bekleme
    wait_at(20.0, 20)

    # 4. nokta -> 0. nokta (20 -> -20), 40 sn (durmadan)
    move_between(20.0, -20.0, 40)

    # Toplam: 10+10+10+10+10+10+20+40 = 120 saniye

    info("*** Mobility senaryosu tanimlaniyor...\n")

    # startMobility ve mobility tanımları build() öncesinde yapılmalıdır.
    net.startMobility(time=0, mob_rep=1, reverse=False)
    net.mobility(sta1, 'start', time=1)
    net.mobility(sta1, 'stop', time=121)
    # 9999: mobility motoru dursa bile sta1 shell'i canlı kalır,
    # CLI'dan komut gönderimi çalışmaya devam eder.
    net.stopMobility(time=9999)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    # sta1 -> sta2 ping testi (120 paket, 1sn arayla)
    sta1.cmd('ping -i 1 -c 120 10.0.0.2 > /tmp/sta1_sta2_ping.txt 2>&1 &')

    # AP geçiş kontrolü: ayrı Python thread
    import threading
    stop_event = threading.Event()
    t = Thread(target=roaming_thread, args=(sta1, net, stop_event), daemon=True)
    t.start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel('info')
topology()

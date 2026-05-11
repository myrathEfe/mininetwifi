from mininet.node import Controller
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference


def topology():
    net = Mininet_wifi(
        controller=Controller,
        link=wmediumd,
        wmediumd_mode=interference
    )

    info("*** Ag baslatildi, dugumler ekleniyor...\n")

    c0 = net.addController('c0')

    # Durak noktaları:
    # 0 -> -20, 0, 0
    # 1 -> -10, 0, 0
    # 2 ->   0, 0, 0
    # 3 ->  10, 0, 0
    # 4 ->  20, 0, 0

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
        position='-20.0,30.0,0.0',
        range=5
    )

    sta3 = net.addStation(
        'sta3',
        ip='10.0.0.3/8',
        mac='00:00:00:00:00:03',
        position='20.0,30.0,0.0',
        range=5
    )

    sta4 = net.addStation(
        'sta4',
        ip='10.0.0.4/8',
        mac='00:00:00:00:00:04',
        position='20.0,-30.0,0.0',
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

    # sta1 icin rota.
    # Burada her eleman yaklasik 1 saniyelik pozisyon gibi dusunulebilir.
    # Ayni konumu tekrar etmek bekleme etkisi olusturur.
    sta1.coord = []

    # 1. noktada 10 saniye bekle: -10,0,0
    for i in range(10):
        sta1.coord.append('-10.0,0.0,0.0')

    # 1 -> 2 arasi 10 saniye: -10'dan 0'a
    for i in range(1, 11):
        x = -10.0 + i
        sta1.coord.append(f'{x},0.0,0.0')

    # 2. noktada 10 saniye bekle: 0,0,0
    for i in range(10):
        sta1.coord.append('0.0,0.0,0.0')

    # 2 -> 3 arasi 10 saniye: 0'dan 10'a
    for i in range(1, 11):
        x = 0.0 + i
        sta1.coord.append(f'{x},0.0,0.0')

    # 3. noktada 10 saniye bekle: 10,0,0
    for i in range(10):
        sta1.coord.append('10.0,0.0,0.0')

    # 3 -> 4 arasi 10 saniye: 10'dan 20'ye
    for i in range(1, 11):
        x = 10.0 + i
        sta1.coord.append(f'{x},0.0,0.0')

    # 4. noktada 20 saniye bekle: 20,0,0
    for i in range(20):
        sta1.coord.append('20.0,0.0,0.0')

    # 4 -> 0 donusu: 20'den -20'ye, 40 saniye
    for i in range(1, 41):
        x = 20.0 - i
        sta1.coord.append(f'{x},0.0,0.0')

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)

    # Tek start-stop kullanıyoruz.
    # Çoklu start-stop yazınca sta1 direkt yanlış konuma düşebiliyor.
    net.mobility(sta1, 'start', time=1)
    net.mobility(sta1, 'stop', time=121)

    net.stopMobility(time=122)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    # sta1 ile sta2 arasında ping.
    # Delay ve packet loss bu dosyaya yazılacak.
    sta1.cmd('ping -i 1 -c 120 10.0.0.2 > /tmp/sta1_sta2_ping.txt 2>&1 &')

    # AP bağlantı logu.
    sta1.cmd(
        'bash -c "for i in $(seq 1 125); do '
        'echo TIME:$i; '
        'iw dev sta1-wlan0 link | grep -E \\"Connected|SSID\\"; '
        'sleep 1; '
        'done" > /tmp/sta1_ap_connection_log.txt 2>&1 &'
    )

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    net.stop()


setLogLevel('info')
topology()

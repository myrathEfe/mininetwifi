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

    # Noktalar:
    # 0 -> -20, 0, 0
    # 1 -> -10, 0, 0
    # 2 ->   0, 0, 0
    # 3 ->  10, 0, 0
    # 4 ->  20, 0, 0

    # sta1 hareket edecek istasyon.
    # İstenen senaryoya göre 1. noktadan baslatiliyor.
    sta1 = net.addStation(
        'sta1',
        ip='10.0.0.1/8',
        mac='00:00:00:00:00:01',
        position='-10.0,0.0,0.0',
        range=5
    )

    # sta2, AP1 tarafinda sabit.
    # sta1 ile haberlesecek istasyon.
    sta2 = net.addStation(
        'sta2',
        ip='10.0.0.2/8',
        mac='00:00:00:00:00:02',
        position='-20.0,30.0,0.0',
        range=5
    )

    # sta3 ve sta4 AP2 tarafinda sabit istasyonlar.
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

    # AP1 merkezi -20,0,0
    # AP2 merkezi 20,0,0
    # Her ikisinin range'i 30 oldugu icin orta bolgede kapsama alanlari kesisir.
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

    # AP1 ve AP2 kablolu olarak birbirine baglaniyor.
    # Boylece sta1 AP2 tarafina gecse bile sta2 ile haberlesebilir.
    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)

    # 1. nokta: -10,0,0
    # Burada 10 saniye bekler.
    net.mobility(sta1, 'start', time=1, position='-10.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=10, position='-10.0,0.0,0.0')

    # 1 -> 2 arasi hareket: 10 saniye
    net.mobility(sta1, 'start', time=10, position='-10.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=20, position='0.0,0.0,0.0')

    # 2. noktada 10 saniye bekleme
    net.mobility(sta1, 'start', time=20, position='0.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=30, position='0.0,0.0,0.0')

    # 2 -> 3 arasi hareket: 10 saniye
    net.mobility(sta1, 'start', time=30, position='0.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=40, position='10.0,0.0,0.0')

    # 3. noktada 10 saniye bekleme
    net.mobility(sta1, 'start', time=40, position='10.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=50, position='10.0,0.0,0.0')

    # 3 -> 4 arasi hareket: 10 saniye
    net.mobility(sta1, 'start', time=50, position='10.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=60, position='20.0,0.0,0.0')

    # 4. noktada 20 saniye bekleme
    net.mobility(sta1, 'start', time=60, position='20.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=80, position='20.0,0.0,0.0')

    # 4 -> 0 donusu
    # Burada bekleme yok, direkt 0. noktaya doner.
    net.mobility(sta1, 'start', time=80, position='20.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=120, position='-20.0,0.0,0.0')

    net.stopMobility(time=121)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    # sta1 - sta2 arasi ping testi
    # Bu dosyadan delay ve packet loss gorulecek.
    sta1.cmd('ping -i 1 -c 120 10.0.0.2 > /tmp/sta1_sta2_ping.txt 2>&1 &')

    # sta1'in hangi AP'ye bagli oldugunu 1 saniye araliklarla kaydet.
    # AP1 MAC: 00:00:00:00:01:01
    # AP2 MAC: 00:00:00:00:02:02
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

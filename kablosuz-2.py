from mininet.node import Controller
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference

def topology():
    net = Mininet_wifi(controller=Controller, link=wmediumd, wmediumd_mode=interference)

    info("Ag baslatildi dugumler ekleniyor...\n")

    c0 = net.addController('c0')

    # istasyonlar
    sta1 = net.addStation('sta1', position='-20.0,0.0,0.0', range=5)
    sta2 = net.addStation('sta2', position='-20.0,30.0,0.0', range=5)
    sta3 = net.addStation('sta3', position='20.0,30.0,0.0', range=5)
    sta4 = net.addStation('sta4', position='20.0,-30.0,0.0', range=5)

    # access pointler
    ap1 = net.addAccessPoint(
        'ap1',
        ssid='ap1-ssid',
        mode='g',
        channel='1',
        position='-20.0,0.0,0.0',
        range=30
    )

    ap2 = net.addAccessPoint(
        'ap2',
        ssid='ap2-ssid',
        mode='g',
        channel='1',
        position='20.0,0.0,0.0',
        range=30
    )

    net.setPropagationModel(model="logDistance", exp=3)

    net.configureWifiNodes()

    # AP'leri kablo ile birbirine bağlama
    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # Mobility, build/start öncesinde tanımlanmalı
    net.startMobility(time=0, mob_rep=1, reverse=False)

    # 1. noktada 10 saniye bekle
    net.mobility(sta1, 'start', time=1, position='-20.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=10, position='-20.0,0.0,0.0')

    # 1 -> 2 arası 10 saniye
    net.mobility(sta1, 'start', time=10, position='-20.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=20, position='-10.0,0.0,0.0')

    # 2 -> 3 arası 10 saniye
    net.mobility(sta1, 'start', time=20, position='-10.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=30, position='0.0,0.0,0.0')

    # 3 -> 4 arası 10 saniye
    net.mobility(sta1, 'start', time=30, position='0.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=40, position='20.0,0.0,0.0')

    # 4. noktada 20 saniye bekle
    net.mobility(sta1, 'start', time=40, position='20.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=60, position='20.0,0.0,0.0')

    # 4 -> başlangıç noktası dönüş, beklemeden
    net.mobility(sta1, 'start', time=60, position='20.0,0.0,0.0')
    net.mobility(sta1, 'stop',  time=100, position='-20.0,0.0,0.0')

    net.stopMobility(time=101)

    info("Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    CLI(net)

    net.stop()


setLogLevel('info')
topology()

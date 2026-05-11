from mininet.node import Controller #Kontrolcu ekleme
from mininet.log import setLogLevel, info #Log bilgileri
from mn_wifi.net import Mininet_wifi #Kablosuz ozellikler
from mn_wifi.cli import CLI #Terminaldeki komutlar icin
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference #agdaki dugumlerin birbirine etkisi
import time

def topology():
    net=Mininet_wifi(controller=Controller,link=wmediumd,wmediumd_mode=interference)

    info("Ag baslatildi dugumler ekleniyor...\n")
    c0=net.addController('c0')
    #istasyon ekleme
    #sta1 ap1 merkezinde
    #sta2 ap1'in xi ile ayni y'si pozitif range'i kadar
    #sta3 ap2'nin xi ile ayni y'si pozitif range'i kadar
    #sta4 ap2'nin xi ile ayni y'si negatif range'i kadar

    sta1=net.addStation('sta1',position='-20.0 ,0.0 ,0.0 ',range=5)
    sta2=net.addStation('sta2',position='-20.0 ,30.0 ,0.0',range=5)
    sta3=net.addStation('sta3',position='20.0 ,30.0, 0.0',range=5)
    sta4=net.addStation('sta4',position='20.0, -30.0, 0.0',range=5)


    #access point
    ap1=net.addAccessPoint('ap1',ssid='ap1-ssid',mode='g',channel='1',position='-20,0,0',range=30)
    ap2=net.addAccessPoint('ap2',ssid='ap2-ssid',mode='g',channel='1',position='20,0,0',range=30)


    #yukarıda yazdıgım konumları hesaplayarak yaptım.


    net.setPropagationModel(model="logDistance", exp=3)

    net.configureWifiNodes()

#access pointleri kablo ile birbirine baglama
    net.addLink(ap1,ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)


    net.build()
    c0.start()
    #Access Pointleri kontrolcu ile baslatma
    ap1.start([c0])
    ap2.start([c0])

    time.sleep(3)

    net.startMobility(time=0)

    # 0 -> 1. nokta / başlangıçta 10 saniye bekleme
    net.mobility(sta1, 'start', time=0, position='-20,0,0')
    net.mobility(sta1, 'stop', time=10, position='-10,0,0')

    net.mobility(sta1, 'start', time=20, position='-10,0,0')
    net.mobility(sta1, 'stop', time=30, position='0,0,0')

    net.mobility(sta1, 'start', time=40, position='0,0,0')
    net.mobility(sta1, 'stop', time=50, position='10,0,0')

    net.mobility(sta1, 'start', time=50, position='10,0,0')
    net.mobility(sta1, 'stop', time=60, position='20,0,0')

    net.mobility(sta1, 'start', time=80, position='0,0,0')
    net.mobility(sta1, 'stop', time=120, position='-20,0,0')

    net.stopMobility(time=120)


    CLI(net)
    net.stop()


setLogLevel('info')
topology()


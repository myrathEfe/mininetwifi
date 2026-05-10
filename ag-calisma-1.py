from mininet.node import Controller #Kontrolcu ekleme
from mininet.log import setLogLevel, info #Log bilgileri
from mn_wifi.net import Mininet_wifi #Kablosuz ozellikler
from mn_wifi.cli import CLI #Terminaldeki komutlar icin
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference #agdaki dugumlerin birbirine etkisi

def topology():
    net=Mininet_wifi(controller=Controller,link=wmediumd,wmediumd_mode=interference)

    info("Ag baslatildi dugumler ekleniyor...\n")
    c0=net.addController('c0')
    #istasyon ekleme
    sta1=net.addStation('sta1',position='10,20,0',range=10)
    sta2=net.addStation('sta2',position='20,20,0',range=10)
    sta3=net.addStation('sta3',position='30,20,0',range=10)
    
    #access point
    ap1=net.addAccessPoint('ap1',ssid='ap1-ssid',mode='g',channel='1',position='30,50,0',range=20)
    ap2=net.addAccessPoint('ap2',ssid='ap2-ssid',mode='g',channel='6',position='50,50,0',range=20)
    ap3=net.addAccessPoint('ap3',ssid='ap3-ssid',mode='g',channel='11',position='70,50,0',range=20)
    
    net.setPropagationModel(model='logDistance',exp=4)
    net.configureWifiNodes()
    net.plotGraph(max x=100, max y=100)

    #access pointleri kablo ile birbirine baglama
    net.addLink(ap1,ap2)
    net.addLink(ap2,ap3)

    net.build()
    c0.start()
    #Access Pointleri kontrolcu ile baslatma
    ap1.start([c0])
    ap2.start([c0])
    ap3.start([c0])

    CLI(net)
    net.stop()


setLogLevel('info')
topology()

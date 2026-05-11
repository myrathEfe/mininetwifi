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

    # sta1 hareketli istasyon.
    # İstenen senaryoya göre 1. noktadan başlıyor.
    sta1 = net.addStation(
        'sta1',
        ip='10.0.0.1/8',
        mac='00:00:00:00:00:01',
        position='-10.0,0.0,0.0',
        range=5
    )

    # sta2 AP1 tarafında sabit.
    # sta1 ile iletişimde olacak istasyon.
    sta2 = net.addStation(
        'sta2',
        ip='10.0.0.2/8',
        mac='00:00:00:00:00:02',
        position='-20.0,30.0,0.0',
        range=5
    )

    # AP2 tarafındaki sabit istasyonlar.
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
    # Range 30 olduğu için kapsama alanları ortada kesişiyor.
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

    # AP1 ve AP2 kablolu olarak birbirine bağlanıyor.
    # Böylece sta1 AP2 tarafına geçse bile sta2 ile haberleşebilir.
    net.addLink(ap1, ap2)

    net.plotGraph(min_x=-50, max_x=50, min_y=-50, max_y=50)

    # ---------------------------------------------------------
    # MOBILITY ROTASI
    # ---------------------------------------------------------
    # Mininet-WiFi aynı koordinatı art arda görünce bazen hata veriyor.
    # Bu yüzden bekleme anlarında 0.01 metrelik çok küçük oynama veriyoruz.
    # Görsel olarak sabit kabul edilir.
    # ---------------------------------------------------------

    sta1.coord = []

    def add_point(x, y=0.0, z=0.0):
        point = f'{x:.2f},{y:.2f},{z:.2f}'

        # Aynı nokta art arda eklenirse mobility hata verebilir.
        # Bu durumda x'i çok az değiştiriyoruz.
        if len(sta1.coord) > 0 and sta1.coord[-1] == point:
            x = x + 0.01
            point = f'{x:.2f},{y:.2f},{z:.2f}'

        sta1.coord.append(point)

    def wait_at(x, seconds):
        for i in range(seconds):
            if i % 2 == 0:
                add_point(x, 0.0, 0.0)
            else:
                add_point(x + 0.01, 0.0, 0.0)

    def move_between(start_x, end_x, seconds):
        step = (end_x - start_x) / seconds
        for i in range(1, seconds + 1):
            x = start_x + step * i
            add_point(x, 0.0, 0.0)

    # 1. noktada 10 saniye bekleme: -10,0,0
    wait_at(-10.0, 10)

    # 1 -> 2 arası 10 saniye: -10'dan 0'a
    move_between(-10.0, 0.0, 10)

    # 2. noktada 10 saniye bekleme: 0,0,0
    wait_at(0.0, 10)

    # 2 -> 3 arası 10 saniye: 0'dan 10'a
    move_between(0.0, 10.0, 10)

    # 3. noktada 10 saniye bekleme: 10,0,0
    wait_at(10.0, 10)

    # 3 -> 4 arası 10 saniye: 10'dan 20'ye
    move_between(10.0, 20.0, 10)

    # 4. noktada 20 saniye bekleme: 20,0,0
    wait_at(20.0, 20)

    # 4 -> 0 dönüşü, beklemeden: 20'den -20'ye
    move_between(20.0, -20.0, 40)

    info("*** Mobility senaryosu tanimlaniyor...\n")

    net.startMobility(time=0, mob_rep=1, reverse=False)

    # Çoklu start-stop yerine tek start-stop kullanıyoruz.
    net.mobility(sta1, 'start', time=1)
    net.mobility(sta1, 'stop', time=121)

    net.stopMobility(time=122)

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    info("*** Olcumler baslatiliyor...\n")

    # sta1 ile sta2 arasında ping ölçümü.
    # Delay ve packet loss bu dosyaya yazılır.
    sta1.cmd('ping -i 1 -c 120 10.0.0.2 > /tmp/sta1_sta2_ping.txt 2>&1 &')

    # sta1'in hangi AP'ye bağlı olduğunu her saniye logla.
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

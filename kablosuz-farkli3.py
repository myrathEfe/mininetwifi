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


def get_x_by_time(t):
    # Noktalar:
    # 0 -> -20
    # 1 -> -10
    # 2 ->   0
    # 3 ->  10
    # 4 ->  20

    # Adim 1: 1 -> 2, 10 saniye
    if 0 <= t < 10:
        return -10.0 + (t * 1.0)

    # Adim 2: 2. noktada 10 saniye bekle
    elif 10 <= t < 20:
        return 0.0

    # Adim 3: 2 -> 3, 10 saniye
    elif 20 <= t < 30:
        return 0.0 + ((t - 20) * 1.0)

    # Adim 4: 3. noktada 10 saniye bekle
    elif 30 <= t < 40:
        return 10.0

    # Adim 5: 3 -> 4, 10 saniye
    elif 40 <= t < 50:
        return 10.0 + ((t - 40) * 1.0)

    # Adim 6: 4. noktada 20 saniye bekle
    elif 50 <= t < 70:
        return 20.0

    # Adim 7: 4 -> 0, 40 saniye
    elif 70 <= t < 110:
        return 20.0 - ((t - 70) * 1.0)

    else:
        return -20.0


def read_ssid(sta1):
    raw = sta1.cmd("iw dev sta1-wlan0 link | grep SSID").strip()

    if "SSID:" in raw:
        return raw.replace("SSID:", "").strip()

    return "unknown"


def force_connect(sta1, target_ap, target_ssid):
    """
    Once Mininet-WiFi tarafindan association zorlanir.
    Olmazsa iw komutu ile baglanmayi dener.
    """

    try:
        sta1.setAssociation(target_ap)
    except Exception:
        sta1.cmd("iw dev sta1-wlan0 disconnect >/dev/null 2>&1")
        time.sleep(0.2)
        sta1.cmd(f"iw dev sta1-wlan0 connect {target_ssid} >/dev/null 2>&1")
        time.sleep(0.2)


def ping_once(sta1):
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

    delay_match = re.search(r"time=([\d.]+)\s*ms", output)

    if delay_match:
        return True, float(delay_match.group(1))

    return False, None


def scenario_thread(net, sta1, ap1, ap2, stop_event):
    with print_lock:
        print("\n========== SENARYO BASLADI ==========")
        print("sta1 noktalar arasinda saniye saniye hareket ettirilecek.")
        print("2, 3 ve 4 numarali noktalarda GERCEKTEN sabit bekleyecek.\n")

    stage_stats = {}
    ap_stats = {}

    last_ap_name = None

    for t in range(TOTAL_TIME):
        if stop_event.is_set():
            break

        loop_start = time.time()

        stage = get_stage_by_time(t)
        x = get_x_by_time(t)

        # Konumu elle ayarla
        sta1.setPosition(f"{x},0,0")

        # Linkleri/grafik bilgisini guncelle
        try:
            net.configLinks()
        except Exception:
            pass

        # x < 0 iken AP1, x >= 0 iken AP2
        if x < 0:
            target_ap = ap1
            target_ap_name = "AP1"
            target_ssid = "ap1-ssid"
        else:
            target_ap = ap2
            target_ap_name = "AP2"
            target_ssid = "ap2-ssid"

        current_ssid = read_ssid(sta1)

        # AP degisimi gerekiyorsa roaming yap
        if current_ssid != target_ssid:
            old_ap_name = last_ap_name if last_ap_name is not None else "unknown"

            force_connect(sta1, target_ap, target_ssid)
            current_ssid = read_ssid(sta1)

            with print_lock:
                print(
                    f"\n[ROAMING] t={t:03d}s | "
                    f"{old_ap_name} -> {target_ap_name} | "
                    f"x={x:6.2f} | "
                    f"target_ssid={target_ssid} | "
                    f"current_ssid={current_ssid}\n"
                )

        last_ap_name = target_ap_name

        if stage not in stage_stats:
            stage_stats[stage] = {
                "sent": 0,
                "received": 0,
                "delays": []
            }

        if target_ap_name not in ap_stats:
            ap_stats[target_ap_name] = {
                "sent": 0,
                "received": 0,
                "delays": []
            }

        stage_stats[stage]["sent"] += 1
        ap_stats[target_ap_name]["sent"] += 1

        success, delay = ping_once(sta1)

        if success:
            stage_stats[stage]["received"] += 1
            stage_stats[stage]["delays"].append(delay)

            ap_stats[target_ap_name]["received"] += 1
            ap_stats[target_ap_name]["delays"].append(delay)

            with print_lock:
                print(
                    f"[PING] t={t:03d}s | "
                    f"stage={stage:<20} | "
                    f"x={x:6.2f} | "
                    f"ap={target_ap_name:<3} | "
                    f"ssid={current_ssid:<10} | "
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
                    f"ap={target_ap_name:<3} | "
                    f"ssid={current_ssid:<10} | "
                    f"LOSS    | "
                    f"sta1->sta2 PAKET KAYBI"
                )

        elapsed = time.time() - loop_start
        sleep_time = max(0, 1.0 - elapsed)
        time.sleep(sleep_time)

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

        print("\n========== SENARYO BITTI ==========\n")


def topology():
    net = Mininet_wifi(
        controller=Controller,
        link=wmediumd,
        wmediumd_mode=interference
    )

    info("*** Dugumler ekleniyor...\n")

    c0 = net.addController("c0")

    sta1 = net.addStation(
        "sta1",
        ip="10.0.0.1/8",
        mac="00:00:00:00:00:01",
        position="-10.0,0.0,0.0",
        range=5
    )

    sta2 = net.addStation(
        "sta2",
        ip="10.0.0.2/8",
        mac="00:00:00:00:00:02",
        position="-20.0,5.0,0.0",
        range=5
    )

    sta3 = net.addStation(
        "sta3",
        ip="10.0.0.3/8",
        mac="00:00:00:00:00:03",
        position="20.0,10.0,0.0",
        range=5
    )

    sta4 = net.addStation(
        "sta4",
        ip="10.0.0.4/8",
        mac="00:00:00:00:00:04",
        position="20.0,-10.0,0.0",
        range=5
    )

    ap1 = net.addAccessPoint(
        "ap1",
        ssid="ap1-ssid",
        mode="g",
        channel="1",
        mac="00:00:00:00:01:01",
        position="-20.0,0.0,0.0",
        range=30
    )

    ap2 = net.addAccessPoint(
        "ap2",
        ssid="ap2-ssid",
        mode="g",
        channel="6",
        mac="00:00:00:00:02:02",
        position="20.0,0.0,0.0",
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

    info("*** Ag build ediliyor...\n")
    net.build()

    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    # Baslangicta sta1'i AP1'e bagla
    force_connect(sta1, ap1, "ap1-ssid")

    info("*** Olcum ve hareket senaryosu baslatiliyor...\n")

    stop_event = threading.Event()

    scenario = Thread(
        target=scenario_thread,
        args=(net, sta1, ap1, ap2, stop_event),
        daemon=True
    )
    scenario.start()

    info("*** CLI baslatiliyor...\n")
    CLI(net)

    info("*** Ag durduruluyor...\n")
    stop_event.set()
    net.stop()


setLogLevel("info")
topology()

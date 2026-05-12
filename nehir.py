import mn_wifi.net as _mn_net
import threading
import matplotlib
matplotlib.use('Agg')         
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import Circle
import os

from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi
from mn_wifi.cli import CLI


NODES = {
    'AP1':  (40,  30),
    'AP2':  (120, 30),
    'STA1': (10,  60),
    'STA2': (70,  60),
    'STA3': (90,  60),
    'STA4': (150, 60),
}
AP_RANGE = 70
IMG_PATH = os.path.expanduser('~/bss_topoloji.png')


def draw_and_save():
    fig, ax = plt.subplots(figsize=(11, 6))
    fig.patch.set_facecolor('#1a1a2e')
    ax.set_facecolor('#16213e')
    ax.set_xlim(-20, 200)
    ax.set_ylim(-10, 130)
    ax.set_aspect('equal')
    ax.set_title('BSS Topolojisi — Mininet-WiFi',
                 color='white', fontsize=14, fontweight='bold', pad=12)
    ax.tick_params(colors='#888888')
    for spine in ax.spines.values():
        spine.set_edgecolor('#333333')

    for center, color in [(NODES['AP1'], '#4fc3f7'),
                           (NODES['AP2'], '#81c784')]:
        ax.add_patch(Circle(center, AP_RANGE,
                            color=color, alpha=0.10, fill=True))
        ax.add_patch(Circle(center, AP_RANGE,
                            color=color, alpha=0.55, linewidth=1.5,
                            linestyle='--', fill=False))

    ax.text(-15, 95, 'BSS 1', color='#4fc3f7',
            fontsize=12, fontweight='bold', alpha=0.85)
    ax.text(136, 95, 'BSS 2', color='#81c784',
            fontsize=12, fontweight='bold', alpha=0.85)
    ax.text(80, 105, 'Overlap Bölgesi', color='#ce93d8',
            fontsize=10, fontstyle='italic', ha='center')

    ax.axhline(y=75, color='#555', linewidth=0.7,
               linestyle=':', alpha=0.5, xmin=0.02, xmax=0.98)
    for i, x in enumerate([10, 70, 90, 150], 1):
        ax.plot(x, 75, 'o', color='#666', markersize=4)
        ax.text(x, 79, str(i), color='#666', fontsize=9, ha='center')

    lines = [
        ('AP1', 'STA1', '#4fc3f7', '-',  0.6),
        ('AP1', 'STA2', '#4fc3f7', '-',  0.6),
        ('AP2', 'STA3', '#81c784', '-',  0.6),
        ('AP2', 'STA4', '#81c784', '-',  0.6),
        ('AP2', 'STA2', '#ce93d8', '--', 0.4),
        ('AP1', 'STA3', '#ce93d8', '--', 0.4),
    ]
    for s, d, c, ls, a in lines:
        x1, y1 = NODES[s]; x2, y2 = NODES[d]
        ax.plot([x1, x2], [y1, y2], color=c,
                linewidth=1.0, linestyle=ls, alpha=a, zorder=3)

    for name, color in [('AP1', '#4fc3f7'), ('AP2', '#81c784')]:
        x, y = NODES[name]
        ax.plot(x, y, 's', color=color, markersize=20,
                markeredgecolor='white', markeredgewidth=1.2, zorder=5)
        ax.text(x, y - 9, name, color=color,
                fontsize=10, fontweight='bold', ha='center')

    sta_colors = {'STA1': '#4fc3f7', 'STA2': '#ce93d8',
                  'STA3': '#ce93d8', 'STA4': '#81c784'}
    for name, color in sta_colors.items():
        x, y = NODES[name]
        ax.plot(x, y, 'o', color=color, markersize=16,
                markeredgecolor='white', markeredgewidth=1.0, zorder=5)
        ax.text(x, y + 7, name, color=color,
                fontsize=9, fontweight='bold', ha='center')

    legend_items = [
        mpatches.Patch(color='#4fc3f7', alpha=0.7, label='BSS1 (kanal 1)'),
        mpatches.Patch(color='#81c784', alpha=0.7, label='BSS2 (kanal 6)'),
        mpatches.Patch(color='#ce93d8', alpha=0.7, label='Overlap (STA2, STA3)'),
    ]
    ax.legend(handles=legend_items, loc='lower right',
              facecolor='#1a1a2e', edgecolor='#444',
              labelcolor='white', fontsize=9)

    ax.set_xlabel('Konum (x)', color='#888', fontsize=9)
    plt.tight_layout()
    plt.savefig(IMG_PATH, dpi=120, bbox_inches='tight',
                facecolor='#1a1a2e')
    plt.close()
    info(f"* Grafik kaydedildi: {IMG_PATH}\n")
    
    os.system(f'eog {IMG_PATH} &')   # GNOME image viewer


def topology():

    net = Mininet_wifi()

    info("* Dugumler olusturuluyor\n")

    ap1 = net.addAccessPoint('ap1', ssid='BSS1', mode='g',
                              channel='1', position='40,30,0', range=70)
    sta1 = net.addStation('sta1', ip='10.0.0.1/8', position='10,60,0')
    sta2 = net.addStation('sta2', ip='10.0.0.2/8', position='70,60,0')

    ap2 = net.addAccessPoint('ap2', ssid='BSS2', mode='g',
                              channel='6', position='120,30,0', range=70)
    sta3 = net.addStation('sta3', ip='10.0.0.3/8', position='90,60,0')
    sta4 = net.addStation('sta4', ip='10.0.0.4/8', position='150,60,0')

    c0 = net.addController('c0')

    info("* Yayilim modeli ayarlanıyor\n")
    net.setPropagationModel(model="logDistance", exp=4)

    info("* Ag baslatiliyor\n")
    net.build()
    c0.start()
    ap1.start([c0])
    ap2.start([c0])

    threading.Thread(target=draw_and_save, daemon=True).start()

    info("* Istasyonlar AP'lere baglanıyor\n")
    sta1.cmd('iwconfig sta1-wlan0 essid BSS1 2>/dev/null')
    sta2.cmd('iwconfig sta2-wlan0 essid BSS1 2>/dev/null')
    sta3.cmd('iwconfig sta3-wlan0 essid BSS2 2>/dev/null')
    sta4.cmd('iwconfig sta4-wlan0 essid BSS2 2>/dev/null')

    info("\n" + "="*50 + "\n")
    info("  BSS1: AP1 | STA1 (x=10) | STA2 (x=70)\n")
    info("  BSS2: AP2 | STA3 (x=90) | STA4 (x=150)\n")
    info("  OVERLAP: STA2 ve STA3\n")
    info(f"  Gorsel: {IMG_PATH}\n")
    info("="*50 + "\n\n")
    info("  Test: pingall\n")
    info("  Test: sta1 ping -c3 10.0.0.4\n")
    info("  Test: sta2 iwconfig\n")
    info("  Test: distance sta2 ap1\n\n")

    CLI(net)
    net.stop()


if _name_ == '_main_':
    setLogLevel('info')
    topology()

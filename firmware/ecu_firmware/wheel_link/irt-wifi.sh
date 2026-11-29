#!/bin/sh
# irt-wifi.sh - keep the i.MX93 on Wi-Fi: the steering wheel's own network
# (IRT-WHEEL) first, the bench hotspot if that is configured and the wheel is
# off. Run at boot by irt-wifi.service; installed by imx93_wifi.sh.
#
# The same steps as bringing Wi-Fi up by hand on this image (connman does not
# manage Wi-Fi here):
#   modprobe moal -> wpa_supplicant (networks + priorities in wpa_supplicant.conf)
#   -> udhcpc, restarted whenever the board joins a different network, so the
#   address always belongs to the network it is actually on.
#
# Keep this file free of tab characters: imx93_wifi.sh types it into the
# board's shell over the serial console, where a tab would trigger completion.

IF=mlan0
DIR=/home/root/irt/wifi
CONF=$DIR/wpa_supplicant.conf
PIDF=/run/irt-wpa.pid

modprobe moal mod_para=nxp/wifi_mod_para.conf 2>/dev/null
i=0
while [ ! -e /sys/class/net/$IF ]; do
    i=$((i + 1))
    if [ $i -gt 20 ]; then
        echo "irt-wifi: no $IF after 20 s - is the Wi-Fi module fitted, did moal load?"
        exit 1
    fi
    sleep 1
done

# Whatever was started by hand before (the old one-off commands)
pkill -f "wpa_supplicant.*$IF" 2>/dev/null
pkill -f "udhcpc.*$IF" 2>/dev/null
sleep 1

wpa_supplicant -B -i $IF -c $CONF -P $PIDF || exit 1

dhcp=""
cur=""
trap 'kill $dhcp 2>/dev/null; kill $(cat $PIDF 2>/dev/null) 2>/dev/null; exit 0' TERM INT

while :; do
    ssid=$(iw dev $IF link 2>/dev/null | sed -n 's/^[[:space:]]*SSID: //p')
    if [ "$ssid" != "$cur" ]; then
        if [ -n "$dhcp" ]; then
            kill $dhcp 2>/dev/null      # -R: gives the old address back
            wait $dhcp 2>/dev/null
        fi
        dhcp=""
        cur=$ssid
        if [ -n "$ssid" ]; then
            echo "irt-wifi: joined \"$ssid\", asking for an address"
            # foreground so it keeps renewing; retries forever without -n
            udhcpc -i $IF -f -R -A 5 &
            dhcp=$!
        else
            echo "irt-wifi: not connected, wpa_supplicant keeps scanning"
        fi
    fi
    if ! kill -0 "$(cat $PIDF 2>/dev/null)" 2>/dev/null; then
        echo "irt-wifi: wpa_supplicant exited, restarting"
        kill $dhcp 2>/dev/null
        exit 1
    fi
    sleep 2
done

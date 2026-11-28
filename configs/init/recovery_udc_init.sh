#!/system/bin/sh
# Discover the mainline MUSB UDC device dynamically (musb-hdrc.N.auto)
# and expose it to Android init / ConfigFS ADB & fastbootd in recovery.

i=0
while [ "$i" -lt 30 ]; do
    for path in /sys/class/udc/*; do
        [ -e "$path" ] || continue
        udc="${path##*/}"
        if [ -n "$udc" ]; then
            setprop sys.usb.controller "$udc"
            exit 0
        fi
    done
    sleep 0.1
    i=$((i + 1))
done
exit 0

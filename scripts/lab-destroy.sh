#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "Jalankan dengan: sudo bash scripts/lab-destroy.sh"
    exit 1
fi

ROUTERS=(bgp-r1 bgp-r2 bgp-r3)

echo "PERINGATAN: Tindakan ini menghapus namespace BGP lab."
echo "FRR host dan konfigurasi /etc/frr tidak akan dihapus."
read -r -p "Ketik DESTROY-BGP-LAB untuk melanjutkan: " confirm

[[ "$confirm" == "DESTROY-BGP-LAB" ]] || {
    echo "Dibatalkan."
    exit 0
}

echo
echo "========== VERIFY DAEMONS STOPPED =========="

for ns in "${ROUTERS[@]}"; do
    if ! ip netns list | awk '{print $1}' | grep -Fxq "$ns"; then
        echo "$ns: namespace tidak ditemukan."
        continue
    fi

    for daemon in bgpd zebra; do
        pidfile="/run/frr/$ns/$daemon.pid"

        if [[ -f "$pidfile" ]]; then
            pid=$(cat "$pidfile" 2>/dev/null || true)

            if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
                if [[ ! -r "/proc/$pid/cmdline" || ! -e "/proc/$pid/exe" ]]; then
                    echo "ERROR: PID $pid aktif tetapi identitasnya tidak dapat diperiksa."
                    exit 1
                fi

                exe=$(readlink "/proc/$pid/exe")
                cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline")
                process_ns=$(readlink "/proc/$pid/ns/net")
                expected_ns=$(ip netns exec "$ns" readlink /proc/self/ns/net)

                if [[ "$exe" == "/usr/lib/frr/bgpd" || "$exe" == "/usr/lib/frr/zebra" ]]; then
                    if [[ "$exe" != "/usr/lib/frr/$daemon" ||
                          " $cmd " != *" -N $ns "* ||
                          "$process_ns" != "$expected_ns" ]]; then
                        echo "ERROR: PID $pid tidak cocok dengan $ns/$daemon."
                        exit 1
                    fi

                    echo "ERROR: $ns/$daemon masih berjalan (PID $pid)."
                    echo "Jalankan lab-stop.sh terlebih dahulu."
                    exit 1
                fi

                echo "ERROR: PID $pid digunakan proses lain. Tidak menghapus namespace."
                exit 1
            fi
        fi
    done
done

echo
echo "========== VERIFY NAMESPACE PROCESS LIST =========="

for ns in "${ROUTERS[@]}"; do
    if ! ip netns list | awk '{print $1}' | grep -Fxq "$ns"; then
        continue
    fi

    pids=$(ip netns pids "$ns")

    if [[ -n "$pids" ]]; then
        echo "ERROR: Masih ada proses di namespace $ns:"
        printf '%s\n' "$pids"
        echo "Tidak menghapus namespace."
        exit 1
    fi
done

echo
echo "========== DELETE LAB NAMESPACES =========="

for ns in "${ROUTERS[@]}"; do
    if ip netns list | awk '{print $1}' | grep -Fxq "$ns"; then
        echo "Deleting $ns"
        ip netns del "$ns"
    fi
done

echo
echo "========== LAB DESTROY COMPLETE =========="
echo "Namespace lab telah dihapus."
echo "Konfigurasi FRR tetap tersimpan di /etc/frr."
echo "Runtime directory tidak dihapus."

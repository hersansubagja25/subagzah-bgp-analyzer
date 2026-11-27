#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "Jalankan dengan: sudo bash scripts/lab-stop.sh"
    exit 1
fi

ROUTERS=(bgp-r1 bgp-r2 bgp-r3)
FRR_BIN=/usr/lib/frr

get_lab_pid() {
    local ns=$1 daemon=$2
    local pidfile="/run/frr/$ns/$daemon.pid"
    local pid exe cmd process_ns expected_ns

    [[ -f "$pidfile" ]] || return 1

    pid=$(cat "$pidfile" 2>/dev/null || true)
    [[ "$pid" =~ ^[0-9]+$ ]] || return 1
    [[ -r "/proc/$pid/cmdline" && -e "/proc/$pid/exe" ]] || return 1

    exe=$(readlink "/proc/$pid/exe")
    cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline")
    process_ns=$(readlink "/proc/$pid/ns/net")
    expected_ns=$(ip netns exec "$ns" readlink /proc/self/ns/net)

    [[ "$exe" == "$FRR_BIN/$daemon" ]] || return 1
    [[ " $cmd " == *" -N $ns "* ]] || return 1
    [[ "$process_ns" == "$expected_ns" ]] || return 1

    printf '%s\n' "$pid"
}

stop_daemon() {
    local ns=$1 daemon=$2 pid

    if ! pid=$(get_lab_pid "$ns" "$daemon"); then
        local pidfile="/run/frr/$ns/$daemon.pid"
        local recorded_pid=""

        if [[ -f "$pidfile" ]]; then
            recorded_pid=$(cat "$pidfile" 2>/dev/null || true)
        fi

        if [[ "$recorded_pid" =~ ^[0-9]+$ ]] &&
           kill -0 "$recorded_pid" 2>/dev/null; then
            echo "ERROR: PID $recorded_pid aktif, tetapi identitas $ns/$daemon tidak cocok."
            echo "Tidak akan menghentikan proses yang belum terverifikasi."
            exit 1
        fi

        echo "$ns: $daemon tidak berjalan atau PID file sudah stale."
        return
    fi

    local current_pid
    current_pid=$(cat "/run/frr/$ns/$daemon.pid" 2>/dev/null || true)

    if [[ "$current_pid" != "$pid" ]]; then
        echo "ERROR: PID file berubah untuk $ns/$daemon."
        exit 1
    fi

    echo "$ns: stopping $daemon (PID $pid)"
    kill -TERM "$pid"

    for _ in {1..40}; do
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "$ns: $daemon stopped"
            return
        fi
        sleep 0.25
    done

    echo "ERROR: $ns $daemon belum berhenti. Tidak memaksa kill."
    exit 1
}

echo "========== STOP BGP DAEMONS =========="
for ns in "${ROUTERS[@]}"; do
    stop_daemon "$ns" bgpd
done

echo
echo "========== STOP ZEBRA DAEMONS =========="
for ns in "${ROUTERS[@]}"; do
    stop_daemon "$ns" zebra
done

echo
echo "========== LAB STOP COMPLETE =========="
echo "Namespace tetap tersedia."
echo "FRR host tidak disentuh."

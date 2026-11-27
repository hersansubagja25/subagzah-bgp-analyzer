#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "Jalankan dengan: sudo bash scripts/lab-start.sh"
    exit 1
fi

ROUTERS=(bgp-r1 bgp-r2 bgp-r3)
FRR_USER=frr
FRR_GROUP=frr
FRR_BIN=/usr/lib/frr

for ns in "${ROUTERS[@]}"; do
    [[ -f "/etc/frr/$ns/zebra.conf" ]] || {
        echo "ERROR: konfigurasi zebra tidak ditemukan: /etc/frr/$ns/zebra.conf"
        exit 1
    }
    [[ -f "/etc/frr/$ns/bgpd.conf" ]] || {
        echo "ERROR: konfigurasi BGP tidak ditemukan: /etc/frr/$ns/bgpd.conf"
        exit 1
    }
done

id "$FRR_USER" >/dev/null
command -v ip >/dev/null
mkdir -p /run/frr

echo "========== ENSURE NAMESPACES =========="
for ns in "${ROUTERS[@]}"; do
    if ! ip netns list | awk '{print $1}' | grep -Fxq "$ns"; then
        echo "Creating $ns"
        ip netns add "$ns"
    else
        echo "$ns already exists"
    fi
done

ensure_veth() {
    local ns_a=$1 dev_a=$2
    local ns_b=$3 dev_b=$4

    local has_a=0 has_b=0
    ip -n "$ns_a" link show "$dev_a" >/dev/null 2>&1 && has_a=1
    ip -n "$ns_b" link show "$dev_b" >/dev/null 2>&1 && has_b=1

    if (( has_a == 1 && has_b == 1 )); then
        echo "$dev_a <-> $dev_b already exists"
        return
    fi

    if (( has_a == 1 || has_b == 1 )); then
        echo "ERROR: veth pair tidak lengkap: $ns_a/$dev_a <-> $ns_b/$dev_b"
        echo "Tidak melakukan perubahan otomatis agar topologi yang ada aman."
        exit 1
    fi

    if ip link show "$dev_a" >/dev/null 2>&1 ||
       ip link show "$dev_b" >/dev/null 2>&1; then
        echo "ERROR: nama interface $dev_a atau $dev_b sudah digunakan di host."
        exit 1
    fi

    echo "Creating veth $dev_a <-> $dev_b"
    ip link add "$dev_a" type veth peer name "$dev_b"
    ip link set "$dev_a" netns "$ns_a"
    ip link set "$dev_b" netns "$ns_b"
}

echo
echo "========== ENSURE VETH LINKS =========="
ensure_veth bgp-r1 r1-eth0 bgp-r2 r2-eth0
ensure_veth bgp-r2 r2-eth1 bgp-r3 r3-eth0

echo
echo "========== CONFIGURE NETWORK =========="
ip -n bgp-r1 link set lo up
ip -n bgp-r1 addr replace 192.0.2.1/32 dev lo
ip -n bgp-r1 addr replace 10.0.12.1/30 dev r1-eth0
ip -n bgp-r1 link set r1-eth0 up

ip -n bgp-r2 link set lo up
ip -n bgp-r2 addr replace 10.0.12.2/30 dev r2-eth0
ip -n bgp-r2 addr replace 10.0.23.1/30 dev r2-eth1
ip -n bgp-r2 link set r2-eth0 up
ip -n bgp-r2 link set r2-eth1 up

ip -n bgp-r3 link set lo up
ip -n bgp-r3 addr replace 203.0.113.3/32 dev lo
ip -n bgp-r3 addr replace 10.0.23.2/30 dev r3-eth0
ip -n bgp-r3 link set r3-eth0 up

for ns in "${ROUTERS[@]}"; do
    ip netns exec "$ns" sysctl -q -w net.ipv4.ip_forward=1
    install -d -o "$FRR_USER" -g "$FRR_GROUP" -m 750 "/run/frr/$ns"
done

daemon_is_running() {
    local ns=$1 daemon=$2 pidfile="/run/frr/$ns/$2.pid"
    local pid cmd exe process_ns expected_ns

    [[ -f "$pidfile" ]] || return 1

    pid=$(cat "$pidfile" 2>/dev/null || true)
    [[ "$pid" =~ ^[0-9]+$ ]] || return 1
    [[ -r "/proc/$pid/cmdline" && -e "/proc/$pid/exe" ]] || return 1

    cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline")
    exe=$(readlink "/proc/$pid/exe")
    process_ns=$(readlink "/proc/$pid/ns/net")
    expected_ns=$(ip netns exec "$ns" readlink /proc/self/ns/net)

    [[ "$exe" == "$FRR_BIN/$daemon" ]] || return 1
    [[ " $cmd " == *" -N $ns "* ]] || return 1
    [[ "$process_ns" == "$expected_ns" ]] || return 1

    return 0
}

start_daemon() {
    local ns=$1 daemon=$2
    local pidfile="/run/frr/$ns/$daemon.pid"
    local config="/etc/frr/$ns/$([[ $daemon == zebra ]] && echo zebra || echo bgpd).conf"

    if daemon_is_running "$ns" "$daemon"; then
        echo "$ns: $daemon already running (PID $(cat "$pidfile"))"
        return
    fi

    if [[ -f "$pidfile" ]]; then
        old_pid=$(cat "$pidfile" 2>/dev/null || true)

        if [[ "$old_pid" =~ ^[0-9]+$ ]] && kill -0 "$old_pid" 2>/dev/null; then
            echo "ERROR: PID $old_pid masih aktif, tetapi identitas daemon tidak cocok."
            echo "Tidak menghapus PID file atau menjalankan daemon baru."
            exit 1
        fi

        echo "$ns: removing stale PID file for $daemon"
        rm -f "$pidfile"
    fi

    echo "$ns: starting $daemon"
    ip netns exec "$ns" "$FRR_BIN/$daemon" \
        -d -N "$ns" -F traditional \
        -f "$config" \
        -i "$pidfile" \
        -z "/run/frr/$ns/zserv.api" \
        -A 127.0.0.1 \
        -u "$FRR_USER" -g "$FRR_GROUP"

    for _ in {1..20}; do
        if daemon_is_running "$ns" "$daemon"; then
            echo "$ns: $daemon started (PID $(cat "$pidfile"))"
            return
        fi
        sleep 0.25
    done

    echo "ERROR: $ns $daemon gagal diverifikasi. Periksa log FRR."
    exit 1
}

echo
echo "========== START FRR DAEMONS =========="
for ns in "${ROUTERS[@]}"; do
    start_daemon "$ns" zebra

    for _ in {1..20}; do
        [[ -S "/run/frr/$ns/zserv.api" ]] && break
        sleep 0.25
    done

    [[ -S "/run/frr/$ns/zserv.api" ]] || {
        echo "ERROR: ZAPI socket tidak tersedia untuk $ns"
        exit 1
    }

    start_daemon "$ns" bgpd
done

echo
echo "========== LAB START COMPLETE =========="
echo "Namespace dan daemon lab sudah diperiksa."
echo "Gunakan vtysh -N bgp-r1 untuk memeriksa router."

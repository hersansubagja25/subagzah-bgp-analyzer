import re
from typing import Any


def parse_bgp_summary(output: str) -> dict[str, Any]:
    result = {
        "router_id": None,
        "local_as": None,
        "table_version": None,
        "rib_entries": None,
        "peers": [],
        "total_neighbors": 0,
    }

    router_match = re.search(
        r"BGP router identifier ([\d.]+), local AS number (\d+)",
        output,
    )

    if router_match:
        result["router_id"] = router_match.group(1)
        result["local_as"] = int(router_match.group(2))

    table_match = re.search(r"BGP table version (\d+)", output)
    if table_match:
        result["table_version"] = int(table_match.group(1))

    rib_match = re.search(r"RIB entries (\d+)", output)
    if rib_match:
        result["rib_entries"] = int(rib_match.group(1))

    for line in output.splitlines():
        parts = line.split()

        if len(parts) < 10:
            continue

        # Neighbor rows start with an IPv4 address.
        if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", parts[0]):
            continue

        try:
            peer = {
                "neighbor": parts[0],
                "version": int(parts[1]),
                "remote_as": int(parts[2]),
                "messages_received": int(parts[3]),
                "messages_sent": int(parts[4]),
                "table_version": int(parts[5]),
                "input_queue": int(parts[6]),
                "output_queue": int(parts[7]),
                "uptime": parts[8],
                "state": parts[9],
            }

            if peer["state"].isdigit():
                peer["prefixes_received"] = int(peer["state"])
                peer["status"] = "Established"
            else:
                peer["prefixes_received"] = 0
                peer["status"] = peer["state"]

            result["peers"].append(peer)

        except (ValueError, IndexError):
            continue

    result["total_neighbors"] = len(result["peers"])
    result["established_neighbors"] = sum(
        peer["status"] == "Established"
        for peer in result["peers"]
    )

    return result

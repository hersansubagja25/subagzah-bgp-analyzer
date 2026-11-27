import ipaddress
import re


def parse_routing_table(output: str) -> dict:
    routes = []

    pattern = re.compile(
        r"^\s*(?P<codes>\S+)\s+"
        r"(?P<prefix>\S+)\s+"
        r"(?P<details>.+)$"
    )

    for line in output.splitlines():
        match = pattern.match(line)
        if not match:
            continue

        data = match.groupdict()

        try:
            prefix = str(ipaddress.ip_network(data["prefix"], strict=False))
        except ValueError:
            continue

        details = data["details"]
        via = re.search(r"\bvia\s+([^,\s]+)", details)
        distance_metric = re.search(r"\[(\d+)/(\d+)\]", details)
        interface = re.search(
            r"(?:via\s+[^,]+|directly connected),\s*([^,\s]+)",
            details,
        )
        weight = re.search(r"\bweight\s+(\d+)", details)
        age = re.search(r",\s*(\d{2}:\d{2}:\d{2})\s*$", details)

        codes = data["codes"]

        routes.append({
            "protocol": codes[0] if codes else None,
            "prefix": prefix,
            "selected": ">" in codes,
            "fib": "*" in codes,
            "next_hop": via.group(1) if via else None,
            "interface": interface.group(1) if interface else None,
            "distance": int(distance_metric.group(1)) if distance_metric else None,
            "metric": int(distance_metric.group(2)) if distance_metric else None,
            "weight": int(weight.group(1)) if weight else None,
            "age": age.group(1) if age else None,
            "raw_details": details,
        })

    return {
        "total_routes": len(routes),
        "routes": routes,
    }

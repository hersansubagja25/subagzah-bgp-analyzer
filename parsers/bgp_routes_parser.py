import ipaddress
import re


def parse_bgp_routes(output: str) -> dict:
    routes = []

    pattern = re.compile(
        r"^\s*(?P<codes>[sdhru*>+=iSrR]+)\s+"
        r"(?P<prefix>\S+)\s+"
        r"(?P<next_hop>\S+)\s*"
        r"(?P<attributes>.*)$"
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

        attributes = data["attributes"].split()
        origin = attributes[-1] if attributes and attributes[-1] in ("i", "e", "?") else None

        as_path = []
        weight = None

        if attributes:
            numeric = attributes[:-1] if origin else attributes

            if data["next_hop"] == "0.0.0.0":
                if numeric:
                    weight = numeric[-1]
            elif numeric:
                if len(numeric) >= 2 and numeric[0] == "0" and numeric[1] == "0":
                    weight = numeric[1]
                    as_path = numeric[2:]
                else:
                    weight = numeric[0]
                    as_path = numeric[1:]

        codes = data["codes"]

        routes.append({
            "prefix": prefix,
            "next_hop": data["next_hop"],
            "status_codes": codes,
            "valid": "*" in codes,
            "best": ">" in codes,
            "multipath": "=" in codes,
            "suppressed": "s" in codes,
            "stale": "S" in codes,
            "as_path": as_path,
            "as_path_string": " ".join(as_path),
            "weight": int(weight) if weight and weight.isdigit() else None,
            "origin": origin,
        })

    return {
        "total_routes": len(routes),
        "routes": routes,
    }

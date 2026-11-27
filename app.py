import json
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template

from collectors.frr_collector import FRRCollector
from parsers.bgp_summary_parser import parse_bgp_summary
from parsers.bgp_routes_parser import parse_bgp_routes
from parsers.routing_table_parser import parse_routing_table
from core.analyzer import NetworkAnalyzer


BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config" / "routers.json"

app = Flask(__name__)
collector = FRRCollector(timeout=5)
analyzer = NetworkAnalyzer()


def load_routers():
    with CONFIG_FILE.open() as file:
        return json.load(file)["routers"]


def collect_router_data(router):
    collected = collector.collect_router(router)
    commands = collected["commands"]

    parsers = {
        "bgp_summary": parse_bgp_summary,
        "bgp_routes": parse_bgp_routes,
        "routing_table": parse_routing_table,
    }

    parsed = {}
    for key, parser in parsers.items():
        command = commands[key]
        if command["success"]:
            parsed[key] = parser(command["output"])
        else:
            parsed[key] = {
                "error": command["error"],
                "total_routes": 0,
                "routes": [],
            }

    summary = parsed["bgp_summary"]
    bgp_routes = parsed["bgp_routes"]

    return {
        "id": router["id"],
        "name": router["name"],
        "hostname": router["hostname"],
        "asn": router["asn"],
        "router_id": router["router_id"],
        "namespace": router["namespace"],
        "status": "online" if collected["success"] else "degraded",
        "bgp": {
            "total_neighbors": summary.get("total_neighbors", 0),
            "established_neighbors": summary.get("established_neighbors", 0),
            "peers": summary.get("peers", []),
            "total_prefixes": bgp_routes.get("total_routes", 0),
            "routes": bgp_routes.get("routes", []),
        },
        "routing_table": parsed["routing_table"],
        "collection": {
            key: {
                "success": value["success"],
                "error": value["error"],
            }
            for key, value in commands.items()
        },
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "SUBAGZAH BGP ANALYZER",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.get("/api/routers")
def get_routers():
    results = []

    for router in load_routers():
        try:
            results.append(collect_router_data(router))
        except Exception as exc:
            results.append({
                "id": router["id"],
                "name": router["name"],
                "asn": router["asn"],
                "status": "error",
                "error": str(exc),
                "collection": {},
            })

    online = sum(item["status"] == "online" for item in results)
    established = sum(
        item.get("bgp", {}).get("established_neighbors", 0)
        for item in results
    )
    neighbors = sum(
        item.get("bgp", {}).get("total_neighbors", 0)
        for item in results
    )
    prefixes = sum(
        item.get("bgp", {}).get("total_prefixes", 0)
        for item in results
    )

    analysis = analyzer.process(results)

    return jsonify({
        "success": True,
        "summary": {
            "total_routers": len(results),
            "online_routers": online,
            "total_neighbors": neighbors,
            "established_neighbors": established,
            "total_prefixes": prefixes,
        },
        "routers": results,
        "analysis": analysis,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    })


@app.get("/api/events")
def get_events():
    return jsonify({
        "success": True,
        **analyzer.get_events(limit=100),
    })


@app.get("/api/routers/<router_id>")
def get_router(router_id):
    router = next(
        (item for item in load_routers() if item["id"] == router_id),
        None,
    )

    if router is None:
        return jsonify({
            "success": False,
            "error": "Router not found",
        }), 404

    try:
        return jsonify({
            "success": True,
            "router": collect_router_data(router),
        })
    except Exception as exc:
        return jsonify({
            "success": False,
            "error": str(exc),
        }), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

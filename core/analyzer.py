import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "analyzer.db"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class NetworkAnalyzer:
    def __init__(self, db_path=DB_PATH):
        self.db_path = str(db_path)
        self.initialize()

    def connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS analyzer_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    snapshot TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    severity TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    router TEXT,
                    timestamp TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_events_timestamp
                ON events(timestamp DESC)
            """)

    def build_snapshot(self, routers):
        snapshot = {
            "routers": {},
            "peers": {},
            "prefixes": {},
            "collection": {},
        }

        for router in routers:
            router_id = router["id"]
            snapshot["routers"][router_id] = {
                "name": router["name"],
                "status": router.get("status", "error"),
            }

            collection = router.get("collection", {})
            snapshot["collection"][router_id] = {
                key: value.get("success", False)
                for key, value in collection.items()
            }

            bgp = router.get("bgp", {})

            if collection.get("bgp_summary", {}).get("success"):
                for peer in bgp.get("peers", []):
                    key = f"{router_id}|{peer['neighbor']}"
                    snapshot["peers"][key] = {
                        "router": router["name"],
                        "neighbor": peer["neighbor"],
                        "status": peer.get("status", "Unknown"),
                    }

            if collection.get("bgp_routes", {}).get("success"):
                for route in bgp.get("routes", []):
                    key = f"{router_id}|{route['prefix']}"
                    snapshot["prefixes"][key] = {
                        "router": router["name"],
                        "prefix": route["prefix"],
                        "next_hop": route.get("next_hop"),
                        "as_path": route.get("as_path_string", ""),
                        "best": route.get("best", False),
                    }

        return snapshot

    def add_event(self, db, severity, event_type, title, description, router):
        db.execute("""
            INSERT INTO events
            (severity, event_type, title, description, router, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            severity,
            event_type,
            title,
            description,
            router,
            utc_now(),
        ))

    def compare(self, db, old, new):
        old_routers = old.get("routers", {})
        new_routers = new["routers"]

        # Router state transitions
        for router_id, current in new_routers.items():
            previous = old_routers.get(router_id)
            if not previous:
                continue

            name = current["name"]
            before = previous["status"]
            after = current["status"]

            if before == "online" and after != "online":
                self.add_event(
                    db, "critical", "router_down",
                    f"{name} is offline",
                    f"{name} changed from online to {after}. Check router and FRR services.",
                    name,
                )
            elif before != "online" and after == "online":
                self.add_event(
                    db, "info", "router_recovered",
                    f"{name} recovered",
                    f"{name} is online again.",
                    name,
                )

        # BGP peer state transitions
        old_peers = old.get("peers", {})
        new_peers = new["peers"]

        for key, current in new_peers.items():
            previous = old_peers.get(key)
            if not previous:
                continue

            if not new["collection"].get(key.split("|")[0], {}).get("bgp_summary"):
                continue

            before = previous["status"]
            after = current["status"]
            name = current["router"]
            neighbor = current["neighbor"]

            if before == "Established" and after != "Established":
                self.add_event(
                    db, "critical", "bgp_peer_down",
                    f"BGP peer down: {name}",
                    f"Neighbor {neighbor} changed from Established to {after}.",
                    name,
                )
            elif before != "Established" and after == "Established":
                self.add_event(
                    db, "info", "bgp_peer_recovered",
                    f"BGP peer recovered: {name}",
                    f"Neighbor {neighbor} is Established again.",
                    name,
                )

        # Prefix changes and route changes
        old_prefixes = old.get("prefixes", {})
        new_prefixes = new["prefixes"]

        valid_router_ids = {
            router_id
            for router_id, flags in new["collection"].items()
            if flags.get("bgp_routes")
        }

        for key, previous in old_prefixes.items():
            router_id = key.split("|")[0]
            if router_id not in valid_router_ids:
                continue

            if key not in new_prefixes:
                self.add_event(
                    db, "warning", "prefix_withdrawn",
                    f"Prefix withdrawn: {previous['prefix']}",
                    f"{previous['prefix']} is no longer present in the BGP table of {previous['router']}.",
                    previous["router"],
                )

        for key, current in new_prefixes.items():
            router_id = key.split("|")[0]
            if router_id not in valid_router_ids:
                continue

            previous = old_prefixes.get(key)

            if previous is None:
                self.add_event(
                    db, "info", "prefix_added",
                    f"New prefix: {current['prefix']}",
                    f"{current['prefix']} appeared in the BGP table of {current['router']}.",
                    current["router"],
                )
                continue

            if previous["next_hop"] != current["next_hop"]:
                self.add_event(
                    db, "warning", "next_hop_changed",
                    f"Next-hop changed: {current['prefix']}",
                    f"{current['router']}: {previous['next_hop']} → {current['next_hop']}.",
                    current["router"],
                )

            if previous["as_path"] != current["as_path"]:
                self.add_event(
                    db, "warning", "as_path_changed",
                    f"AS-PATH changed: {current['prefix']}",
                    f"{current['router']}: {previous['as_path'] or 'Local'} → {current['as_path'] or 'Local'}.",
                    current["router"],
                )

            if previous["best"] != current["best"]:
                self.add_event(
                    db, "warning", "best_route_changed",
                    f"Best route changed: {current['prefix']}",
                    f"Best-route selection changed on {current['router']}.",
                    current["router"],
                )

    def process(self, routers):
        snapshot = self.build_snapshot(routers)

        with self.connect() as db:
            row = db.execute(
                "SELECT snapshot FROM analyzer_state WHERE id = 1"
            ).fetchone()

            initialized = row is not None

            if initialized:
                previous = json.loads(row["snapshot"])
                self.compare(db, previous, snapshot)

            db.execute("""
                INSERT INTO analyzer_state (id, snapshot, updated_at)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    snapshot = excluded.snapshot,
                    updated_at = excluded.updated_at
            """, (json.dumps(snapshot), utc_now()))

        return {
            "initialized": initialized,
            "message": (
                "Analysis active" if initialized
                else "Baseline initialized; monitoring changes from now on"
            ),
            "events": self.get_events(limit=20),
        }

    def get_events(self, limit=50):
        limit = max(1, min(int(limit), 200))
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

        with self.connect() as db:
            counts = db.execute("""
                SELECT severity, COUNT(*) AS total
                FROM events
                WHERE timestamp >= ?
                GROUP BY severity
            """, (since,)).fetchall()

            rows = db.execute("""
                SELECT id, severity, event_type, title,
                       description, router, timestamp
                FROM events
                ORDER BY id DESC
                LIMIT ?
            """, (limit,)).fetchall()

        summary = {
            "critical": 0,
            "warning": 0,
            "info": 0,
        }
        for row in counts:
            summary[row["severity"]] = row["total"]

        return {
            "summary": summary,
            "total_24h": sum(summary.values()),
            "items": [dict(row) for row in rows],
        }

import tempfile
import unittest
from pathlib import Path

from core.analyzer import NetworkAnalyzer


def make_router(peer_status="Established", routes=None):
    if routes is None:
        routes = [
            {
                "prefix": "192.0.2.1/32",
                "next_hop": "10.0.12.1",
                "as_path_string": "65001",
                "best": True,
            },
            {
                "prefix": "203.0.113.3/32",
                "next_hop": "10.0.23.2",
                "as_path_string": "65003",
                "best": True,
            },
        ]

    return {
        "id": "bgp-r2",
        "name": "R2",
        "status": "online",
        "collection": {
            "bgp_summary": {"success": True},
            "bgp_routes": {"success": True},
            "routing_table": {"success": True},
        },
        "bgp": {
            "peers": [{
                "neighbor": "10.0.12.1",
                "status": peer_status,
            }],
            "routes": routes,
        },
    }


class AnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.analyzer = NetworkAnalyzer(
            Path(self.temp.name) / "test.db"
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_baseline_and_network_changes(self):
        baseline = make_router()
        result = self.analyzer.process([baseline])
        self.assertFalse(result["initialized"])

        changed_routes = [
            {
                "prefix": "192.0.2.1/32",
                "next_hop": "10.0.12.9",
                "as_path_string": "65001 65099",
                "best": False,
            }
        ]

        changed = make_router(
            peer_status="Idle",
            routes=changed_routes,
        )
        result = self.analyzer.process([changed])

        self.assertTrue(result["initialized"])

        events = self.analyzer.get_events(100)["items"]
        event_types = {event["event_type"] for event in events}

        expected = {
            "bgp_peer_down",
            "prefix_withdrawn",
            "next_hop_changed",
            "as_path_changed",
            "best_route_changed",
        }

        self.assertTrue(expected.issubset(event_types))

    def test_peer_recovery(self):
        self.analyzer.process([
            make_router(peer_status="Idle")
        ])

        self.analyzer.process([
            make_router(peer_status="Established")
        ])

        events = self.analyzer.get_events(100)["items"]
        event_types = {event["event_type"] for event in events}

        self.assertIn("bgp_peer_recovered", event_types)

    def test_router_recovery(self):
        self.analyzer.process([make_router()])

        offline = make_router()
        offline["status"] = "degraded"
        offline["collection"] = {
            "bgp_summary": {"success": False},
            "bgp_routes": {"success": False},
            "routing_table": {"success": False},
        }
        offline["bgp"] = {"peers": [], "routes": []}

        self.analyzer.process([offline])
        self.analyzer.process([make_router()])

        events = self.analyzer.get_events(100)["items"]
        event_types = {event["event_type"] for event in events}

        self.assertIn("router_down", event_types)
        self.assertIn("router_recovered", event_types)


if __name__ == "__main__":
    unittest.main(verbosity=2)

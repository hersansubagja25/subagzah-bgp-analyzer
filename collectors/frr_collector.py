import subprocess
from typing import Any


class FRRCollector:
    """Read-only collector for FRRouting instances in Linux namespaces."""

    def __init__(self, timeout: int = 5):
        self.timeout = timeout

    def _run_command(self, namespace: str, command: str) -> dict[str, Any]:
        try:
            result = subprocess.run(
                [
                    "sudo", "-n", "ip", "netns", "exec",
                    namespace, "vtysh", "-N", namespace,
                    "-c", command,
                ],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )

            success = result.returncode == 0
            stderr = result.stderr.strip()

            return {
                "success": success,
                "output": result.stdout.strip(),
                "stderr": stderr,
                "error": None if success else (
                    stderr or f"Command exited with code {result.returncode}"
                ),
                "returncode": result.returncode,
            }

        except subprocess.TimeoutExpired:
            message = f"Command timeout after {self.timeout} seconds"
            return {
                "success": False,
                "output": "",
                "stderr": "",
                "error": message,
                "returncode": None,
            }

        except OSError as exc:
            return {
                "success": False,
                "output": "",
                "stderr": "",
                "error": str(exc),
                "returncode": None,
            }

    def collect_router(self, router: dict[str, Any]) -> dict[str, Any]:
        namespace = router["namespace"]

        commands = {
            "bgp_summary": "show bgp summary",
            "bgp_routes": "show bgp ipv4 unicast",
            "routing_table": "show ip route",
        }

        results = {
            key: self._run_command(namespace, command)
            for key, command in commands.items()
        }

        return {
            "router_id": router["id"],
            "name": router["name"],
            "asn": router["asn"],
            "router_id_address": router["router_id"],
            "namespace": namespace,
            "commands": results,
            "success": all(
                result["success"] for result in results.values()
            ),
        }

# SUBAGZAH BGP ANALYZER

**BGP Monitoring and Intelligent Network Analysis Dashboard**

A Python-based network monitoring project designed to collect, parse, monitor, and analyze BGP routing information from FRRouting (FRR) routers.

## Key Features

- Router availability monitoring
- BGP peer session monitoring
- BGP prefix and route analysis
- AS-PATH and next-hop inspection
- Routing table monitoring
- Intelligent network event detection
- Router and BGP peer recovery detection
- SQLite event storage
- Web-based monitoring dashboard

## Intelligent Analysis Engine

The analyzer detects the following events:

| Event | Severity |
|---|---|
| Router Down | Critical |
| BGP Peer Down | Critical |
| Router Recovered | Info |
| BGP Peer Recovered | Info |
| Prefix Withdrawn | Warning |
| Prefix Added | Info |
| Next-Hop Changed | Warning |
| AS-PATH Changed | Warning |
| Best Route Changed | Warning |

## Technology Stack

- Python
- Flask
- FRRouting (FRR)
- SQLite
- HTML5, CSS3, JavaScript
- Linux Network Namespaces

## Network Lab Topology

| Router | AS Number | Router ID |
|---|---:|---|
| R1 | 65001 | 1.1.1.1 |
| R2 | 65002 | 2.2.2.2 |
| R3 | 65003 | 3.3.3.3 |

Three routers connected through eBGP sessions across three autonomous systems.

## Project Structure

- app.py — Flask application and API
- collectors/ — FRR data collection
- parsers/ — BGP and routing data parsers
- core/ — Intelligent analysis engine
- config/ — Router configuration
- scripts/ — Lab management scripts
- static/ — Dashboard CSS and JavaScript
- templates/ — Dashboard HTML
- tests/ — Automated tests
- data/ — Local analyzer database

## Installation

Clone the repository:

    git clone https://github.com/hersansubagja25/subagzah-bgp-analyzer.git
    cd subagzah-bgp-analyzer

Create a virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate

Install dependencies:

    pip install -r requirements.txt

## Run the Lab

Start:

    sudo bash scripts/lab-start.sh

Stop:

    sudo bash scripts/lab-stop.sh

## Run the Dashboard

    python app.py

Open http://127.0.0.1:5000 in your browser.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | / | Dashboard |
| GET | /api/health | Application health |
| GET | /api/routers | Router monitoring |
| GET | /api/routers/<router_id> | Router details |
| GET | /api/events | Event history |

## Run Tests

    python -m unittest discover -s tests -v

Current automated test coverage includes baseline snapshots, network changes, peer recovery, and router recovery.

## Skills Demonstrated

- Network Engineering
- BGP Routing and Troubleshooting
- Network Monitoring
- Python Automation
- Network Data Parsing
- Linux Networking
- Web Application Development

## Author

**SUBAGZAH**

Network Engineering | Network Automation | BGP

GitHub: https://github.com/hersansubagja25

Instagram: https://www.instagram.com/Subagzah/

---

Built for learning, experimentation, and network engineering portfolio development.

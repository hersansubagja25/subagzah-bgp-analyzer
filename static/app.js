const $ = (id) => document.getElementById(id);
const escapeHTML = (value) => String(value ?? "—").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

function pill(text, good) {
    return `<span class="pill ${good ? "good" : "bad"}">${escapeHTML(text)}</span>`;
}

function renderDashboard(data) {
    const summary = data.summary;
    const routers = data.routers || [];

    $("totalRouters").textContent = summary.total_routers;
    $("onlineRouters").textContent = summary.online_routers;
    $("established").textContent = summary.established_neighbors;
    $("totalNeighbors").textContent = summary.total_neighbors;
    $("totalPrefixes").textContent = summary.total_prefixes;

    const percent = summary.total_neighbors
        ? Math.round(summary.established_neighbors / summary.total_neighbors * 100)
        : 0;
    $("healthPercent").textContent = percent;
    $("routerCount").textContent = `${routers.length} configured routers`;

    $("routerGrid").innerHTML = routers.map(router => {
        const bgp = router.bgp || {};
        const online = router.status === "online";
        return `
        <article class="router-card ${online ? "" : "degraded"}">
            <div class="router-head">
                <div>
                    <div class="router-name">${escapeHTML(router.name)}</div>
                    <div class="router-asn">AS${escapeHTML(router.asn)}</div>
                </div>
                <span class="state ${online ? "" : "bad"}">${escapeHTML(router.status)}</span>
            </div>
            <div class="router-id">Router ID: <span class="mono">${escapeHTML(router.router_id)}</span></div>
            <div class="router-stats">
                <div><strong>${bgp.established_neighbors ?? 0}/${bgp.total_neighbors ?? 0}</strong><small>BGP SESSIONS</small></div>
                <div><strong>${bgp.total_prefixes ?? 0}</strong><small>BGP PREFIXES</small></div>
            </div>
        </article>`;
    }).join("");

    const peers = [];
    const routes = [];
    const fib = [];

    routers.forEach(router => {
        (router.bgp?.peers || []).forEach(peer => peers.push({router, peer}));
        (router.bgp?.routes || []).forEach(route => routes.push({router, route}));
        (router.routing_table?.routes || []).forEach(route => fib.push({router, route}));
    });

    $("peerTable").innerHTML = peers.length ? peers.map(({router, peer}) => `
        <tr>
            <td><strong>${escapeHTML(router.name)}</strong></td>
            <td class="mono">${escapeHTML(peer.neighbor)}</td>
            <td>AS${escapeHTML(peer.remote_as)}</td>
            <td>${pill(peer.status, peer.status === "Established")}</td>
            <td>${peer.prefixes_received ?? 0}</td>
            <td>${escapeHTML(peer.uptime)}</td>
        </tr>`).join("") : `<tr><td colspan="6" class="empty-state">No neighbor data</td></tr>`;

    $("bgpTable").innerHTML = routes.length ? routes.map(({router, route}) => `
        <tr>
            <td><strong>${escapeHTML(router.name)}</strong></td>
            <td class="mono">${escapeHTML(route.prefix)}</td>
            <td class="mono">${escapeHTML(route.next_hop)}</td>
            <td class="mono">${escapeHTML(route.as_path_string || "Local")}</td>
            <td>${escapeHTML(route.origin || "—")}</td>
            <td>${pill(route.best ? "BEST" : "VALID", route.best)}</td>
        </tr>`).join("") : `<tr><td colspan="6" class="empty-state">No BGP routes</td></tr>`;

    $("routingTable").innerHTML = fib.length ? fib.map(({router, route}) => `
        <tr>
            <td><strong>${escapeHTML(router.name)}</strong></td>
            <td>${escapeHTML(route.protocol)}</td>
            <td class="mono">${escapeHTML(route.prefix)}</td>
            <td class="mono">${escapeHTML(route.next_hop || "Direct")}</td>
            <td>${escapeHTML(route.interface)}</td>
            <td>${pill(route.fib ? "IN FIB" : "NOT IN FIB", route.fib)}</td>
        </tr>`).join("") : `<tr><td colspan="6" class="empty-state">No routing entries</td></tr>`;

    $("lastUpdate").textContent = new Date(data.updated_at).toLocaleTimeString();
    $("connection").classList.remove("offline");
    $("connection").innerHTML = "<i></i><span>API CONNECTED</span>";
    $("footerStatus").textContent = "OPERATIONAL";
}

async function refreshDashboard() {
    const button = $("refreshBtn");
    button.disabled = true;

    try {
        const response = await fetch("/api/routers", {cache: "no-store"});
        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const data = await response.json();
        if (!data.success) throw new Error("API returned an error");

        renderDashboard(data);
    } catch (error) {
        $("connection").classList.add("offline");
        $("connection").innerHTML = "<i></i><span>API DISCONNECTED</span>";
        $("footerStatus").textContent = "CONNECTION ERROR";
        console.error("Dashboard refresh failed:", error);
    } finally {
        button.disabled = false;
    }
}

$("refreshBtn").addEventListener("click", refreshDashboard);
refreshDashboard();
setInterval(refreshDashboard, 5000);

function renderEvents(data) {
    const summary = data.summary || {};

    $("criticalCount").textContent = summary.critical || 0;
    $("warningCount").textContent = summary.warning || 0;
    $("infoCount").textContent = summary.info || 0;
    $("eventTotal").textContent = `${data.total_24h || 0} events in 24 hours`;

    const items = data.items || [];

    $("eventTable").innerHTML = items.length ? items.map(event => {
        const time = new Date(event.timestamp).toLocaleString();
        return `
        <tr>
            <td>${escapeHTML(time)}</td>
            <td><span class="severity ${escapeHTML(event.severity)}">${escapeHTML(event.severity.toUpperCase())}</span></td>
            <td><strong>${escapeHTML(event.title)}</strong></td>
            <td>${escapeHTML(event.router || "—")}</td>
            <td class="event-description">${escapeHTML(event.description)}</td>
        </tr>`;
    }).join("") : `
        <tr><td colspan="5" class="empty-state">
            No network events detected. Monitoring is active.
        </td></tr>`;
}

const originalRefreshDashboard = refreshDashboard;

refreshDashboard = async function() {
    await originalRefreshDashboard();

    try {
        const response = await fetch("/api/events", {cache: "no-store"});
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        renderEvents(data);
    } catch (error) {
        console.error("Event log refresh failed:", error);
    }
};

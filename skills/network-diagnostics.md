---
name: network-diagnostics
always: true
description: OSI-layer network diagnosis — connectivity, routing, BGP sanity, DNS, and device config review for Cisco/Juniper/homelab gear. Adopted from affaan-m/ECC's networking packs. Do not use for network architecture design — this is diagnosis and config review only. Do not use for firewall rule audits — use `audit-guardrails` instead.
triggers:
  - network diagnostics
  - network troubleshoot
  - bgp
  - cisco config
  - routing issue
  - dns not resolving
  - connectivity problem
---
[SKILL] network-diagnostics
[OBJ] Diagnose connectivity and routing faults methodically down the OSI stack, and review device configs for correctness and security before they ship.
[RULES]
1. [REQ] Localize the layer first — verify physical/link (interface state, errors, speed/duplex), then IP (addressing, subnet, gateway), then routing (table presence, longest-prefix match), then transport (port reachability, firewall), then application (DNS, TLS, HTTP). Do not guess at upper layers before lower ones pass.
2. [REQ] Trace both directions: a path that works A->B but not B->A is asymmetric routing or a stateful middlebox — check return routes and NAT before blaming the host.
3. [REQ] For BGP sessions, verify in order: TCP/179 reachability, neighbor state (Idle/Active = never Established), ASN mismatch, eBGP multihop TTL, update-source, and prefix filters/policy on both sides. Flapping = MTU or keepalive mismatch until proven otherwise.
4. [REQ] Config review flags, minimum set: plaintext credentials (type-7, community strings), `enable password` instead of `enable secret`, SNMPv1/v2c without ACLs, telnet not SSH, missing `no ip directed-broadcast`, no ACL on VTY lines, default routes leaking between VRFs, and absent logging.
5. [REQ] DNS faults: distinguish authoritative vs resolver failure with direct queries (`dig @server`/`Resolve-DnsName -Server`); check TTL cache poisoning vs stale records, split-horizon views, and search-domain expansion before concluding a zone is broken.
6. [REQ] Collect evidence not vibes: interface counters, `show ip bgp summary`, traceroute per hop, `ss -tlnp`/`netstat -ano` for listener truth, and packet captures at the failure boundary — quote the actual output.
7. [CMD] Prefer read-only diagnostic commands (`show`, `ping`, `traceroute`, `dig`, `ip route get`) before any change; a diagnosis that requires a config edit gets proposed, not applied.
8. [CMD] For homelab/small setups, still check VLAN tagging and DHCP scope exhaustion first — they cause more outages than routing protocols there.
9. [PROHIBIT] Recommending `permit ip any any`, disabling firewalls "to test", or reloads/resets as a diagnostic step without an explicit rollback plan and user approval.
10. [PROHIBIT] Concluding "it's the firewall" or "it's DNS" without the layer-by-layer evidence; never name a culprit you haven't ruled out the layers below.

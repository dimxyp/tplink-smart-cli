# TP-Link Smart CLI

Small Python CLI tool to manage a TP-Link Easy Smart switch (e.g. TL-SG1024DE) via its web interface.

> Warning: this script talks directly to the switch's internal CGI endpoints.
> Use at your own risk and always test on a non‑production device first.

## Features

- Enable / disable ports
- View port admin status and link speed
- Set PVID (802.1Q VLAN ID) per port
- Change VLAN membership (ACCESS / TAGGED / NOT MEMBER)
- View VLAN tagging for all ports in a compact table


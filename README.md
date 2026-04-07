# TP-Link Smart CLI

Small Python CLI tool to manage a TP-Link Easy Smart switch (e.g. TL-SG1024DE) via its web interface.

Warning: this script talks directly to the switch's internal CGI endpoints. Use at your own risk and always test on a non‑production device first.

## Features

- Enable / disable ports
- View port admin status and link speed
- Set PVID (802.1Q VLAN ID) per port
- Change VLAN membership (ACCESS / TAGGED / NOT MEMBER)
- View VLAN tagging for all ports in a compact table

## Requirements

- Python 3.8+
- requests library

Install dependencies:
```bash
pip install requests
```
## Configuration

Edit the top of switch.py and set:
```bash
SWITCH_IP = "192.168.1.101"  # your switch IP
USERNAME  = "admin"
PASSWORD  = "MYPASS"
```
## Usage

### Port enable / disable

Enable port 18:
```bash
python3 switch.py -p 18 --enable
```
Disable port 18:
```bash
python3 switch.py -p 18 --disable
```
### View port status and speed

Single port:
```bash
python3 switch.py -p 18 --view
```
All ports:
```bash
python3 switch.py -p ALL --view
```
### VLAN / PVID

Set PVID 60 on port 18 (PVID only):
```bash
python3 switch.py -p 18 --vlan 60
```
Make port 16 ACCESS (untagged) member of VLAN 50 and set PVID=50:
```bash
python3 switch.py -p 16 --vlan-access 50
```
Make port 16 TAGGED member of VLAN 50 (PVID unchanged):
```bash
python3 switch.py -p 16 --vlan-tagged 50
```
Remove port 16 from VLAN 50:
```bash
python3 switch.py -p 16 --vlan-none 50
```
### VLAN view

VLAN roles for a single port:
```bash
python3 switch.py -p 18 --vlan-view
```
VLAN roles for all ports:
```bash
python3 switch.py -p ALL --vlan-view
```
Example VLAN table output:
```bash
VID  Name      P01  P02  P03  ... P24
1    Default   U    U    U        U
2    WAN       .    .    .        T
50   IOT       T    .    .        .
60   CCTV      T    .    .        .
```
Legend:
- U = ACCESS (untagged)
- T = TAGGED
- . = not a member

## Disclaimer

This project is unofficial and not affiliated with TP-Link.
Use at your own risk; configuration changes are applied directly to the switch.

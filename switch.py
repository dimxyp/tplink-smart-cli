#!/usr/bin/env python3
import argparse
import re
import requests

# ==== CONFIG ====
SWITCH_IP = "192.168.1.X"
USERNAME = "admin"
PASSWORD = "PASS"

BASE_URL = f"http://{SWITCH_IP}/"

LOGIN_URL          = BASE_URL + "logon.cgi"
MENU_URL           = BASE_URL + "Menu.htm"
PORT_SETTINGS_URL  = BASE_URL + "PortSettingRpm.htm"
PORT_SET_CGI_URL   = BASE_URL + "port_setting.cgi"
VLAN_PVID_SET_URL  = BASE_URL + "vlanPvidSet.cgi"
VLAN_PAGE_URL      = BASE_URL + "Vlan8021QRpm.htm"
VLAN_SET_URL       = BASE_URL + "qvlanSet.cgi"

PORT_NUM = 24  # TL-SG1024DE


# ==== LOGIN / SESSION ====

def login_and_get_session() -> requests.Session:
    s = requests.Session()

    # STEP 1: GET root
    try:
        s.get(BASE_URL, timeout=5)
    except Exception as e:
        print(f"Login: FAILED (GET / error: {e})")
        return s

    # STEP 2: POST /logon.cgi
    payload = {
        "username": USERNAME,
        "password": PASSWORD,
        "logon": "Login",
    }

    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "Accept-Encoding": "gzip, deflate",
        "Accept-Language": "en-US,en;q=0.9,el;q=0.8",
        "Cache-Control": "max-age=0",
        "Connection": "keep-alive",
        "Content-Type": "application/x-www-form-urlencoded",
        "Host": SWITCH_IP,
        "Origin": f"http://{SWITCH_IP}",
        "Referer": f"http://{SWITCH_IP}/Logout.htm",
        "Upgrade-Insecure-Requests": "1",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36 Edg/146.0.0.0",
    }

    try:
        s.post(LOGIN_URL, data=payload, headers=headers, timeout=5)
    except Exception as e:
        print(f"Login: FAILED (POST /logon.cgi error: {e})")
        return s

    # STEP 3: GET Menu.htm & PortSettingRpm.htm για να βεβαιωθούμε ότι είμαστε “μέσα”
    try:
        r2 = s.get(MENU_URL, timeout=5)
        r3 = s.get(PORT_SETTINGS_URL, timeout=5)
    except Exception as e:
        print(f"Login: FAILED (Menu/PortSetting error: {e})")
        return s

    if r2.status_code == 200 and r3.status_code == 200:
        print("Login: OK")
    else:
        print(f"Login: FAILED (Menu={r2.status_code}, PortSetting={r3.status_code})")

    return s


# ==== PORT STATE (ENABLE/DISABLE) ====

def set_port_state(
    session: requests.Session,
    port: int,
    enabled: bool,
    speed: int = 1,
    flowcontrol: int = 0,
) -> None:
    state = 1 if enabled else 0

    params = {
        "portid": port,
        "state": state,
        "speed": speed,
        "flowcontrol": flowcontrol,
        "apply": "Apply",
    }

    r = session.get(PORT_SET_CGI_URL, params=params, timeout=5)
    if r.status_code == 200:
        status = "ENABLED" if enabled else "DISABLED"
        print(f"Port {port}: {status}")
    else:
        print(f"Port {port}: FAILED (HTTP {r.status_code})")


# ==== VLAN PVID (BITMASK) ====

def port_to_pbm(port: int) -> int:
    if port < 1 or port > PORT_NUM:
        raise ValueError(f"Port must be in 1..{PORT_NUM}")
    return 1 << (port - 1)


def set_port_pvid(session: requests.Session, port: int, pvid: int) -> None:
    pbm = port_to_pbm(port)

    params = {
        "pbm": pbm,
        "pvid": pvid,
    }

    r = session.get(VLAN_PVID_SET_URL, params=params, timeout=5)
    if r.status_code == 200:
        print(f"Port {port}: PVID set to {pvid}")
    else:
        print(f"Port {port}: FAILED to set PVID {pvid} (HTTP {r.status_code})")


# ==== VLAN 802.1Q MEMBERSHIP (READ / WRITE) ====

def read_qvlan_table(session: requests.Session):
    r = session.get(VLAN_PAGE_URL, timeout=5)
    if r.status_code != 200:
        raise RuntimeError(f"GET Vlan8021QRpm.htm failed: {r.status_code}")

    text = r.text

    def extract_array(name, is_str=False):
        pattern = rf"{name}\s*:\s*\[([^\]]*)\]"
        m = re.search(pattern, text)
        if not m:
            raise RuntimeError(f"Could not find {name} array in VLAN page")
        raw = m.group(1).strip()
        if not raw:
            return []
        if is_str:
            # names: ['Default', 'WAN', ...]
            items = re.findall(r"'([^']*)'", raw)
            return items
        else:
            # vids / tagMbrs / untagMbrs: numbers, hex or decimal
            items = []
            for part in raw.split(","):
                p = part.strip()
                if not p:
                    continue
                if p.startswith("0x") or p.startswith("0X"):
                    items.append(int(p, 16))
                else:
                    items.append(int(p))
            return items

    vids       = extract_array("vids")
    names      = extract_array("names", is_str=True)
    tag_mbrs   = extract_array("tagMbrs")
    untag_mbrs = extract_array("untagMbrs")

    table = {}
    for i, vid in enumerate(vids):
        name = names[i] if i < len(names) else ""
        tag  = tag_mbrs[i] if i < len(tag_mbrs) else 0
        untag = untag_mbrs[i] if i < len(untag_mbrs) else 0
        table[vid] = {
            "name": name,
            "tag_mask": tag,
            "untag_mask": untag,
        }

    return table


def masks_to_seltypes(tag_mask: int, untag_mask: int, port_num: int = PORT_NUM):
    """
      0 = untagged member
      1 = tagged member
      2 = not member
    """
    sel = []
    for p in range(1, port_num + 1):
        bit = 1 << (p - 1)
        if untag_mask & bit:
            sel.append(0)
        elif tag_mask & bit:
            sel.append(1)
        else:
            sel.append(2)
    return sel


def seltypes_to_masks(sel, port_num: int = PORT_NUM):
    tag_mask = 0
    untag_mask = 0
    for p in range(1, port_num + 1):
        v = sel[p - 1]
        bit = 1 << (p - 1)
        if v == 0:
            untag_mask |= bit
        elif v == 1:
            tag_mask |= bit
    return tag_mask, untag_mask


def write_vlan_membership(
    session: requests.Session,
    vid: int,
    vname: str,
    sel_types,
):
    """
      vid, vname, selType_1..selType_PORT_NUM, qvlan_add=Add/Modify
    """
    payload = {
        "vid": vid,
        "vname": vname,
    }
    for i, v in enumerate(sel_types, start=1):
        payload[f"selType_{i}"] = v

    payload["qvlan_add"] = "Add/Modify"

    r = session.get(VLAN_SET_URL, params=payload, timeout=5)
    if r.status_code == 200:
        print(f"VLAN {vid} ({vname}): membership updated")
    else:
        print(f"VLAN {vid} ({vname}): FAILED to update (HTTP {r.status_code})")


def set_vlan_port_mode(
    session: requests.Session,
    vid: int,
    port: int,
    mode: str,
):
    """
      mode = "untagged" -> selType=0
      mode = "tagged"   -> selType=1
      mode = "none"     -> selType=2
    """
    vlan_table = read_qvlan_table(session)
    if vid not in vlan_table:
        raise ValueError(f"VLAN {vid} not found in switch (existing: {list(vlan_table.keys())})")

    info = vlan_table[vid]
    name = info["name"]
    tag_mask = info["tag_mask"]
    untag_mask = info["untag_mask"]

    sel = masks_to_seltypes(tag_mask, untag_mask, PORT_NUM)

    idx = port - 1
    if idx < 0 or idx >= PORT_NUM:
        raise ValueError(f"Port must be in 1..{PORT_NUM}")

    if mode == "untagged":
        sel[idx] = 0
    elif mode == "tagged":
        sel[idx] = 1
    elif mode == "none":
        sel[idx] = 2
    else:
        raise ValueError("mode must be 'untagged', 'tagged', or 'none'")

    write_vlan_membership(session, vid, name, sel)


# ==== VLAN VIEW HELPERS ====

def get_port_vlan_roles(session: requests.Session):
    """
      { vid: { "name": str,
               "roles": {port: "ACCESS"/"TAGGED"/"NO"} } }
    """
    vlan_table = read_qvlan_table(session)
    result = {}

    for vid, info in vlan_table.items():
        name = info["name"]
        tag_mask = info["tag_mask"]
        untag_mask = info["untag_mask"]

        roles = {}
        for port in range(1, PORT_NUM + 1):
            bit = 1 << (port - 1)
            if untag_mask & bit:
                roles[port] = "ACCESS"   # untagged
            elif tag_mask & bit:
                roles[port] = "TAGGED"
            else:
                roles[port] = "NO"
        result[vid] = {"name": name, "roles": roles}

    return result


def show_vlan_view_for_port(session: requests.Session, port: int):
    vlan_roles = get_port_vlan_roles(session)

    print(f"VLAN view for port {port}:")
    for vid in sorted(vlan_roles.keys()):
        info = vlan_roles[vid]
        name = info["name"]
        role = info["roles"][port]
        print(f"  VLAN {vid:4d} ({name:10s}) : {role}")


def show_vlan_view_all_ports(session: requests.Session):
    vlan_roles = get_port_vlan_roles(session)

    col_width = 4

    left = f"{'VID':>4} {'Name':<8} "
    header_ports = "".join(f"{('P'+str(p).zfill(2)):<{col_width}}" for p in range(1, PORT_NUM + 1))
    print(left + header_ports)
    print("-" * (len(left) + len(header_ports)))

    for vid in sorted(vlan_roles.keys()):
        info = vlan_roles[vid]
        name = info["name"]
        roles = info["roles"]

        row_left = f"{vid:4d} {name:<8} "
        row_ports = ""
        for p in range(1, PORT_NUM + 1):
            r = roles[p]
            if r == "ACCESS":
                ch = "U"   # untagged
            elif r == "TAGGED":
                ch = "T"
            else:
                ch = "."
            row_ports += f"{ch:^{col_width}}"   # κεντραρισμένο στη στήλη

        print(row_left + row_ports)


# ==== PORT VIEW (ENABLE/DISABLE STATUS) ====

def read_port_info(session: requests.Session):
    """
      1 = enabled, 0 = disabled
      spd_act: list[int]  (actual link speed code)
    """
    r = session.get(PORT_SETTINGS_URL, timeout=5)
    if r.status_code != 200:
        raise RuntimeError(f"GET PortSettingRpm.htm failed: {r.status_code}")
    text = r.text

    def extract_array(name):
        m = re.search(rf"{name}\s*:\s*\[([^\]]*)\]", text)
        if not m:
            raise RuntimeError(f"Could not find {name} array in PortSettingRpm.htm")
        raw = m.group(1).strip()
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        return [int(x) for x in parts[:PORT_NUM]]

    states  = extract_array("state")
    spd_act = extract_array("spd_act")
    return states, spd_act

def speed_label_from_code(code: int) -> str:
    if code == 0:
        return "-"
    elif code in (2, 3):      # 10MH / 10MF
        return "10   M"
    elif code in (4, 5):      # 100MH / 100MF
        return "100  M"
    elif code == 6:           # 1000MF
        return "1000 M"
    else:
        return "-"            # N/A

def show_port_view_for_port(session: requests.Session, port: int):
    states, spd_act = read_port_info(session)
    idx = port - 1
    if idx < 0 or idx >= PORT_NUM:
        raise ValueError(f"Port must be in 1..{PORT_NUM}")

    state = states[idx]
    status = "ENABLED" if state == 1 else "DISABLED"

    speed = speed_label_from_code(spd_act[idx])

    print(f"Port {port}: {status}, speed={speed}")

def show_port_view_all_ports(session: requests.Session):
    states, spd_act = read_port_info(session)
    print(f"{'Port':>4}  {'Status':<8}  {'Speed':<6}")
    print("-" * 24)
    for p in range(1, PORT_NUM + 1):
        idx = p - 1
        s = states[idx]
        status = "ENABLED" if s == 1 else "DISABLED"
        speed = speed_label_from_code(spd_act[idx])
        print(f"{p:4d}  {status:<8}  {speed:<6}")

# ==== CLI PARSING ====

def parse_args():
    parser = argparse.ArgumentParser(description="Control TL-SG1024DE ports and VLANs via HTTP")

    parser.add_argument(
        "-p", "--port",
        required=True,
        help="Port number (1-24) or 'ALL' for all ports",
    )

    # Enable/disable group
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--enable", action="store_true", help="Enable (no shut) port")
    group.add_argument("--disable", action="store_true", help="Disable (shut) port")

    # PVID (simple)
    parser.add_argument(
        "--vlan",
        type=int,
        help="Set PVID (VLAN ID) for this port (PVID only)",
    )

    # VLAN membership helpers
    parser.add_argument(
        "--vlan-access",
        type=int,
        help="Make this port ACCESS (untagged) member of given VLAN ID and set PVID to it",
    )
    parser.add_argument(
        "--vlan-tagged",
        type=int,
        help="Make this port TAGGED member of given VLAN ID (trunk-like). PVID unchanged",
    )
    parser.add_argument(
        "--vlan-none",
        type=int,
        help="Remove this port from given VLAN ID (Not Member)",
    )

    # VLAN view
    parser.add_argument(
        "--vlan-view",
        action="store_true",
        help="Show VLAN tagging/untagged membership for this port (or ALL)",
    )

    # Port enable/disable view
    parser.add_argument(
        "--view",
        action="store_true",
        help="Show port enable/disable status for this port (or ALL)",
    )

    # Optional speed/flowcontrol for enable/disable
    parser.add_argument(
        "--speed",
        type=int,
        default=1,
        help="Speed code (as used in 'speed' param, default 1)",
    )
    parser.add_argument(
        "--flowcontrol",
        type=int,
        default=0,
        help="Flowcontrol param (0/1, default 0)",
    )

    return parser.parse_args()


# ==== MAIN ====

def main():
    args = parse_args()

    # handle port / ALL
    if args.port.upper() == "ALL":
        port_all = True
        port = None
    else:
        port_all = False
        port = int(args.port)

    if (
        not args.enable and not args.disable
        and args.vlan is None
        and args.vlan_access is None
        and args.vlan_tagged is None
        and args.vlan_none is None
        and not args.vlan_view
        and not args.view
    ):
        print("You must specify one of: --enable, --disable, --view, --vlan, --vlan-access, --vlan-tagged, --vlan-none, --vlan-view")
        return

    session = login_and_get_session()

    # VLAN view
    if args.vlan_view:
        if port_all:
            show_vlan_view_all_ports(session)
        else:
            show_vlan_view_for_port(session, port)

        if (
            not args.enable and not args.disable
            and args.vlan is None
            and args.vlan_access is None
            and args.vlan_tagged is None
            and args.vlan_none is None
            and not args.view
        ):
            return

    # Port enable/disable view
    if args.view:
        if port_all:
            show_port_view_all_ports(session)
        else:
            show_port_view_for_port(session, port)

        if (
            not args.enable and not args.disable
            and args.vlan is None
            and args.vlan_access is None
            and args.vlan_tagged is None
            and args.vlan_none is None
            and not args.vlan_view
        ):
            return

    # Port state
    if args.enable or args.disable:
        if port_all and args.disable:
            # hard‑block disabling ALL ports
            print("ERROR: Refusing to run '-p ALL --disable' to avoid disabling all ports.")
            print("Run per-port disables explicitly, e.g.: -p 18 --disable")
            return

        if port_all and args.enable:
            print("ERROR: '-p ALL --enable' is not supported. Use a specific port.")
            return

        if port_all:
            # nothing else to do for --enable/--disable with ALL
            return

        enabled = args.enable
        set_port_state(
            session=session,
            port=port,
            enabled=enabled,
            speed=args.speed,
            flowcontrol=args.flowcontrol,
        )

    # Simple PVID-only
    if args.vlan is not None and not port_all:
        set_port_pvid(session, port, args.vlan)

    # VLAN membership helpers (ACCESS/TAGGED/NONE)
    if args.vlan_access is not None and not port_all:
        vid = args.vlan_access
        set_vlan_port_mode(session, vid, port, "untagged")
        set_port_pvid(session, port, vid)

    if args.vlan_tagged is not None and not port_all:
        vid = args.vlan_tagged
        set_vlan_port_mode(session, vid, port, "tagged")

    if args.vlan_none is not None and not port_all:
        vid = args.vlan_none
        set_vlan_port_mode(session, vid, port, "none")


if __name__ == "__main__":
    main()

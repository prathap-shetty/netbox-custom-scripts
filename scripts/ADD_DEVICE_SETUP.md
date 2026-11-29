# NetBox setup for `add_network_device.py`

Use this to prepare a fresh NetBox instance so the **Commission New Device**
script (`scripts/add_network_device.py`) can create devices, assign IPs, rack
devices and create cables.

Copy the prompt below into an AI coding assistant (for example Claude Code) that
has access to your NetBox instance. You can also follow it by hand as a checklist.
The example values come from the `dc3` lab site.

````markdown
# Task: prepare a NetBox instance so the `add_network_device.py` custom script works

You are setting up NetBox (tested on 4.4.5) from scratch so that the custom script
"Commission New Device" (`scripts/add_network_device.py` in
https://github.com/prathap-shetty/netbox-custom-scripts) can create devices,
assign IPs, rack devices and create cables.

## Before you start: ask me for these
1. NetBox URL. Read the API token from the `NETBOX_TOKEN` environment variable.
   Never print it or write it to a file.
2. Region name, site name(s), and tenant name.
3. The IP range for each role in the table under step 3, for each site.
4. Device types to support (manufacturer + model), with the interface → label
   mapping for each.
5. Device role names.

Use the REST API (or pynetbox) so every change appears in NetBox's change log.
Check whether an object exists before you create it; never create duplicates.
Do not delete or change existing objects without asking me.

## How the script finds things (follow these rules exactly)
- **Device name** = `<site name>-<network type>-<role name>-<device ID>`, lowercased,
  with spaces turned into `-` (e.g. `dc3-pod1-leaf-1`). Keep site and role names short.
  Network type is one of `pod1`, `pod2`, `pod3`, `azA`, `azB`.
- **Interfaces** come only from the device type's interface templates. The script
  stops if a device type has none.
- **IP assignment is driven by the interface _label_.** For each labelled interface,
  the script looks for a prefix whose **scope is the Site** (not a Location or
  Region) and which carries a **tag whose name equals the label**. If a device has
  one of the labels below and the site has no matching prefix, the whole run stops
  and nothing is created. Interfaces whose labels are not in the table below are
  ignored.
- Region, site and tenant are required. The site must belong to the selected region.

## Steps

### 1. Organisation
- Create the Region, the Site(s) inside it (status `active`), and the Tenant.

### 2. Tags (names must match exactly; they are case-sensitive)
`oob-mgmt`, `loopback0`, `loopback1`, `loopback2`,
`spine-a-uplink`, `spine-b-uplink`, `vpc-peerlink`,
`leaf-access`, `leaf-cpe`, `leaf-wan`

### 3. Prefixes: one per tag per site, scoped to the Site, global VRF
| Tag | What the script assigns | Status | Lab example (dc3) |
|---|---|---|---|
| `oob-mgmt` | next free IP, keeping the prefix length (e.g. `/24`); also set as the device's primary IPv4 | active | `192.168.99.0/24` |
| `loopback0` | next free IP as `/32` | active | `10.99.0.0/24` |
| `loopback1` | next free IP as `/32` | active | `10.99.1.0/24` |
| `loopback2` | next free IP as `/32` | active | `10.99.2.0/24` |
| `spine-a-uplink` | new child `/31` (first IP), or the other half of the cabled peer's `/31` | container | `10.99.10.0/24` |
| `spine-b-uplink` | same as above | container | `10.99.20.0/24` |
| `vpc-peerlink` | same as above | container | `10.99.30.0/24` |
| `leaf-wan` | same as above | container | `172.18.10.0/24` |
| `leaf-cpe` | same as above | container | `172.18.20.0/24` |
| `leaf-access` | same as above | container | `172.18.30.0/24` |

Before creating each prefix, check it doesn't overlap an existing one. Give each
prefix a short description, e.g. "DC3 Loopback0 range".

**Same last octet** (form option, on by default): `oob-mgmt` and `loopback0/1/2`
get the same host number on each device (e.g. mgmt `.10`, loopbacks `.10`). The
script uses the lowest number free in all four prefixes. This is simplest when all
four prefixes are the same size (e.g. all `/24`).

### 4. Manufacturer and device types
- Create the Manufacturer and each Device Type (set the correct `u_height` for racking).
- Add interface templates, and set the **label** on every interface that should get
  an IP. Lab example, Cisco N9K-C9300V:

| Interface | Type | Label |
|---|---|---|
| `mgmt0` | 1000base-t, mgmt only | `oob-mgmt` |
| `loopback0` / `loopback1` / `loopback2` | virtual | `loopback0` / `loopback1` / `loopback2` |
| `Ethernet1/1` | 10gbase-lr | `spine-a-uplink` |
| `Ethernet1/2` | 10gbase-lr | `spine-b-uplink` |
| `Ethernet1/3` | 10gbase-lr | `leaf-cpe` |
| `Ethernet1/4` | 10gbase-lr | `leaf-wan` |
| `Ethernet1/5` | 10gbase-lr | `leaf-access` |
| `Ethernet1/8` | 10gbase-lr | `vpc-peerlink` |

- Use each label on only one interface per device type.
- The device on the other end of a link (CPE, WAN router, spine) should carry the
  same label on its facing port. The two ends then share one `/31` when they are
  cabled through the patch plan.

### 5. Device roles
Create short role names (e.g. `leaf`, `spine`); the role name becomes part of the
device name. Platform is optional.

### 6. Racks (optional)
Create racks in the site. The script's Rack Position field takes one entry per
device: `40` (default rack), `RACK02:40`, `RACK02:` (auto-place) or blank. Rack
names must be unique within the site.

### 7. Load the script into NetBox
1. Create a Data Source: type `git`, URL
   `https://github.com/prathap-shetty/netbox-custom-scripts.git` (use HTTPS, not
   SSH, unless the NetBox containers have an SSH key mounted). Sync it.
2. Customization → Scripts → Add: choose the data source and the file
   `scripts/add_network_device.py`. Tick **Auto sync enabled** so later merges are
   picked up when the data source syncs.

### 8. Verify (report each result to me)
1. For each site, list every label from the step 3 table that has no matching tagged
   prefix. The list must be empty.
2. For each device type, list labelled interface templates and flag any label that
   appears twice.
3. Run the script with **Commit unchecked** (dry run) for 2 device IDs, e.g.
   `1,2`, and show me the output.
4. Only after I confirm, run it with Commit checked for one test device. Show the
   IPs it assigned, then ask me whether to keep or delete that device.

## Patch plan format (for cabling, used later)
One line per cable: `<DEVICE_ID>|<A_INTERFACE>=<B_DEVICE_NAME>:<B_INTERFACE>`,
e.g. `2|Ethernet1/8=dc3-pod1-leaf-1:Ethernet1/8`. The `<DEVICE_ID>|` prefix may be
left out when only one device ID is given. List each link once, under either end.
````

## Notes
- Labels the script does not know (for example `loopback3`, `loopback4`) are
  ignored, so those interfaces get no IP.
- VXLAN-EVPN requirements (pod location with `pod_id`, VLAN groups) are not
  needed for this script. See `VXLAN_README.md`.

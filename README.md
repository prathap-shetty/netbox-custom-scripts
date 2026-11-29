# netbox-custom-scripts

NetBox custom scripts for a lab VXLAN-EVPN fabric.

## Docs

- [NetBox setup for add_network_device.py](scripts/ADD_DEVICE_SETUP.md)
- [VXLAN-EVPN script](scripts/VXLAN_README.md)
- `assign_ztp_serial.py`: assign a serial the ZTP Lite controller reported as unknown
  (`serial_not_found`) to a device. Needs `ZTP_CONTROLLER_URL` and
  `ZTP_UNKNOWN_DEVICES_TOKEN` in the NetBox environment; no plugin.

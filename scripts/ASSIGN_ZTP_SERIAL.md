# Assign ZTP serial

`assign_ztp_serial.py` assigns a serial number reported by the ZTP Lite controller to a
NetBox device. It does not need a plugin.

A device whose serial is not in NetBox fails ZTP registration with `serial_not_found`.
The controller lists those serials on a read-only feed, `GET /api/v1/unknown-devices`.
Each entry has the vendor, platform and model the device reported, when it was first and
last seen, and how often. The script reads the feed and lets you choose a serial and a
device. It then writes the serial to that device, and the next ZTP attempt matches.

## Setup

1. On the controller, set the feed token in `.env.lite` and recreate the API:

   ```bash
   openssl rand -hex 32   # use as ZTP_UNKNOWN_DEVICES_TOKEN; must differ from the dashboard token
   docker compose --env-file .env.lite -f compose.lite.yaml up -d ztp-api
   ```

2. Add these variables to the NetBox container environment (for netbox-docker, the
   `netbox` service, for example `env/netbox.env`):

   ```dotenv
   ZTP_CONTROLLER_URL=http://10.10.10.1
   ZTP_UNKNOWN_DEVICES_TOKEN=<same value as on the controller>
   # Only for a lab https URL with a self-signed certificate:
   # ZTP_CONTROLLER_VERIFY_TLS=false
   ```

   `ZTP_CONTROLLER_URL` is the controller's Nginx address: `ZTP_BIND_ADDRESS` on
   `ZTP_HTTP_PORT` (default port 80). NetBox must have a route to that address; Nginx
   listens only on the bind address, not on every host interface.
   Restart NetBox (and its worker) after changing the environment.

3. Copy `assign_ztp_serial.py` into the NetBox scripts directory, or upload it under
   **Customization > Scripts**.

Check the feed from the NetBox host:

```bash
curl -s -H "Authorization: Bearer $ZTP_UNKNOWN_DEVICES_TOKEN" \
  http://10.10.10.1/api/v1/unknown-devices
```

## Use

1. Boot the device. Its first ZTP attempt fails with `serial_not_found`.
2. Open **Assign ZTP serial**. **Unknown serial** lists each serial with the reported
   vendor, platform, model and last attempt.
3. Choose the serial and the NetBox device, then run the script.
4. On the next attempt the device matches and its serial leaves the list.

The device still needs everything else ZTP checks: platform, device type model,
staged status, management IP and config context.

## Checks

| Situation | Result |
|---|---|
| Serial no longer in the feed | Aborts: reload the form |
| Serial already on another device | Aborts, naming that device |
| Device already has a different serial | Aborts unless **Replace existing serial** is ticked |
| Reported model differs from the device type | Warning only; ZTP may still reject the model |

The change is recorded in the NetBox changelog.

## Messages in the serial list

| Shown | Cause |
|---|---|
| `Set ZTP_CONTROLLER_URL and ZTP_UNKNOWN_DEVICES_TOKEN in NetBox` | Variables missing from the NetBox environment |
| `ZTP controller unreachable: ...` | Wrong URL, or NetBox cannot reach the controller |
| `ZTP controller returned HTTP 401` | Token differs from the controller's |
| `ZTP controller returned HTTP 404` | Feed disabled: `ZTP_UNKNOWN_DEVICES_TOKEN` blank on the controller |
| `No unknown serials reported` | No `serial_not_found` failures pending |

## Security

Devices report serials without authentication. Anyone on the ZTP network can add an
entry, so check the serial on the chassis label or console before assigning it.
vEOS and cEOS report the system MAC as their serial. The token only reads the feed;
the controller never writes to NetBox.

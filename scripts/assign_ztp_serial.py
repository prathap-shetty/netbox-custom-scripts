"""Assign a serial reported to the ZTP Lite controller to a NetBox device.

A device whose serial is not in NetBox fails ZTP registration with serial_not_found.
The controller lists those serials (with the vendor, platform and model the device
reported) on a read-only, token-protected feed. This script reads that feed, lets the
operator choose a serial and a device, and writes the serial to the device. The next
ZTP attempt of that device then matches it. No plugin is required.

NetBox container environment:
    ZTP_CONTROLLER_URL          e.g. http://10.10.10.1 (controller Nginx on ZTP_BIND_ADDRESS)
    ZTP_UNKNOWN_DEVICES_TOKEN   same value as the controller's ZTP_UNKNOWN_DEVICES_TOKEN
    ZTP_CONTROLLER_VERIFY_TLS   "false" to skip TLS verification for a lab https URL

Reported values come from the device and are not proof of identity. Check the serial on
the chassis label or console before assigning it.
"""

import os
import re
from datetime import datetime, timezone

import requests
from django import forms
from django.db import transaction

from dcim.models import Device
from extras.scripts import BooleanVar, ObjectVar, Script, ScriptVariable
from utilities.exceptions import AbortScript

SERIAL = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
TIMEOUT = 5


def fetch_unknown_devices():
    """Return the controller feed. Raises RuntimeError without exposing the token."""
    url = os.environ.get("ZTP_CONTROLLER_URL", "").rstrip("/")
    token = os.environ.get("ZTP_UNKNOWN_DEVICES_TOKEN", "")
    if not url or not token:
        raise RuntimeError("Set ZTP_CONTROLLER_URL and ZTP_UNKNOWN_DEVICES_TOKEN in NetBox")
    verify = os.environ.get("ZTP_CONTROLLER_VERIFY_TLS", "true").lower() != "false"
    try:
        response = requests.get(
            url + "/api/v1/unknown-devices",
            headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
            timeout=TIMEOUT,
            verify=verify,
        )
    except requests.RequestException as exc:
        raise RuntimeError("ZTP controller unreachable: " + type(exc).__name__) from None
    if response.status_code != 200:
        raise RuntimeError(f"ZTP controller returned HTTP {response.status_code}")
    try:
        devices = response.json()["devices"]
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("ZTP controller returned an unexpected response") from None
    return [d for d in devices if isinstance(d, dict) and SERIAL.match(str(d.get("serial", "")))]


def describe(device):
    seen = datetime.fromtimestamp(int(device.get("last_seen") or 0), timezone.utc)
    reported = " ".join(str(device.get(k) or "?") for k in ("vendor", "platform", "model"))
    return (
        f"{device['serial']} - {reported} "
        f"(seen {device.get('count', 1)}x, last {seen:%Y-%m-%d %H:%M} UTC)"
    )


def serial_choices():
    """Evaluated each time the form renders or validates, so the list stays current."""
    try:
        devices = fetch_unknown_devices()
    except RuntimeError as exc:
        return [("", f"--- {exc} ---")]
    if not devices:
        return [("", "--- No unknown serials reported ---")]
    return [("", "---------")] + [(d["serial"], describe(d)) for d in devices]


class ControllerSerialVar(ScriptVariable):
    """Choice list read from the controller when the form is shown, not at import."""

    form_field = forms.ChoiceField

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.field_attrs["choices"] = serial_choices


class AssignZtpSerial(Script):
    class Meta:
        name = "Assign ZTP serial"
        description = "Assign a serial reported to the ZTP controller to a device"
        commit_default = True
        scheduling_enabled = False

    serial = ControllerSerialVar(
        label="Unknown serial",
        description="Serial, reported vendor/platform/model and last attempt",
    )
    device = ObjectVar(model=Device, description="NetBox device that should own this serial")
    replace_serial = BooleanVar(
        required=False,
        default=False,
        label="Replace existing serial",
        description="Allow overwriting a serial the device already has",
    )

    def run(self, data, commit):
        serial = data["serial"]
        device = data["device"]
        try:
            reported = {d["serial"]: d for d in fetch_unknown_devices()}
        except RuntimeError as exc:
            raise AbortScript(str(exc))
        if serial not in reported:
            raise AbortScript(f"{serial} is no longer reported as unknown; reload the form")
        report = reported[serial]

        with transaction.atomic():
            device = Device.objects.select_for_update().get(pk=device.pk)
            owner = Device.objects.filter(serial__iexact=serial).exclude(pk=device.pk).first()
            if owner:
                raise AbortScript(f"Serial {serial} is already on device {owner.name}")
            if device.serial and device.serial != serial and not data["replace_serial"]:
                raise AbortScript(
                    f"{device.name} already has serial {device.serial}; "
                    "tick 'Replace existing serial' to overwrite it"
                )

            model = (report.get("model") or "").upper()
            names = {
                (device.device_type.model or "").upper(),
                (device.device_type.part_number or "").upper(),
            }
            if model and model not in names:
                self.log_warning(
                    f"Reported model {model} differs from device type "
                    f"{device.device_type.model}; ZTP identity checks may still reject it"
                )

            if hasattr(device, "snapshot"):
                device.snapshot()
            previous = device.serial
            device.serial = serial
            device.full_clean()
            device.save()

        self.log_success(f"Assigned serial {serial} to {device.name}", device)
        if previous:
            self.log_info(f"Previous serial was {previous}")
        self.log_info(
            "The device matches on its next ZTP attempt. Check status, platform and "
            "ZTP config context if registration still fails."
        )
        return f"{device.name}: serial {serial}"

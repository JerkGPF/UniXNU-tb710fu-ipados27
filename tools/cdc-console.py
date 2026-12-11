#!/usr/bin/env python3
"""Talk to the TB710FU CDC-ACM console over libusb, without cdc_acm or dialout.

    ./tools/cdc-console.py --log logs/console.log          # stream to a file
    ./tools/cdc-console.py --wait 120 --log logs/c.log     # wait for enumeration first
    ./tools/cdc-console.py --send edl                      # kernel -> 9008
    ./tools/cdc-console.py --probe                         # is it there?

Why not /dev/ttyACM0:

On this host the user is uid 1000 with no dialout/plugdev membership and
cdc_acm is not even loaded, so the kernel's tty node is not something the
automation can rely on. adb works, which proves the usbfs device nodes are
reachable, so this drives the very same interface through libusb: it detaches
cdc_acm if it happens to be bound, claims interface 1, and reads the bulk IN
endpoint. Nothing here needs root, udev rules or a group.

Interface layout, from package/Tb710fuUsbCdc/CdcAcmProtocol.c (67-byte
configuration descriptor, 2 interfaces):

    interface 0  CDC control    EP 0x82  interrupt IN   (notifications)
    interface 1  CDC data       EP 0x01  bulk OUT       (commands to the kernel)
                                EP 0x81  bulk IN        (kernel log / shell)

Identity, from CdcXnu.c:1592: VID 0x1209 / PID 0x0001, serial TB710FUCDC001.
0x1209 is pid.codes (open-hardware test IDs), so pass --serial if another device
on the bus ever uses the same pair.

The kernel buffers console output in a ring before the transport starts
(CdcLogRing), so connecting late still yields the boot log from the beginning.
Sending "edl" makes cdc_edl_reset() issue PSCI SYSTEM_RESET2 and drops the
tablet straight into 9008 - that is what closes the flash -> log -> reflash loop
without a human pressing keys.
"""
import argparse
import errno
import sys
import time
from pathlib import Path

try:
    import usb.core
    import usb.util
except ImportError:
    sys.exit('cdc-console: needs pyusb (python3 -m pip install --user pyusb)')

DEFAULT_VID = 0x1209          # pid.codes
DEFAULT_PID = 0x0001
DEFAULT_SERIAL = 'TB710FUCDC001'
IFACE_DATA = 1
EP_IN = 0x81
EP_OUT = 0x01
CTRL_IFACE = 0
READ_SIZE = 4096
READ_TIMEOUT_MS = 500


def say(msg):
    print(f'== {msg}', file=sys.stderr, flush=True)


def find(vid, pid, serial, timeout):
    """Return the device, waiting up to `timeout` seconds for it to enumerate."""
    deadline = time.time() + max(0, timeout)
    announced = False
    while True:
        for dev in usb.core.find(find_all=True, idVendor=vid, idProduct=pid) or []:
            if serial:
                try:
                    got = usb.util.get_string(dev, dev.iSerialNumber)
                except Exception:
                    got = None
                if got and got != serial:
                    continue
            return dev
        if time.time() >= deadline:
            return None
        if not announced:
            say(f'waiting for {vid:04x}:{pid:04x}'
                f'{f" serial {serial}" if serial else ""} (up to {timeout}s)')
            announced = True
        time.sleep(0.5)


def open_device(dev):
    """Detach any kernel driver, claim the data interface, and say hello."""
    try:
        dev.set_configuration()
    except usb.core.USBError as e:
        # already configured is fine
        if e.errno not in (errno.EBUSY, None):
            say(f'set_configuration: {e}')

    for iface in (CTRL_IFACE, IFACE_DATA):
        try:
            if dev.is_kernel_driver_active(iface):
                dev.detach_kernel_driver(iface)
                say(f'detached kernel driver from interface {iface}')
        except (usb.core.USBError, NotImplementedError):
            pass

    usb.util.claim_interface(dev, IFACE_DATA)

    # CDC-ACM: raise DTR/RTS so a device that gates output on line state starts
    # talking. Harmless if the kernel side ignores it.
    try:
        dev.ctrl_transfer(0x21, 0x22, 0x0003, CTRL_IFACE, b'', timeout=1000)
    except usb.core.USBError:
        pass
    return dev


def probe(dev):
    def safe(fn, default='?'):
        try:
            return fn()
        except Exception:
            return default
    print(f'device   : {dev.idVendor:04x}:{dev.idProduct:04x} '
          f'bus {dev.bus} addr {dev.address} speed {safe(lambda: dev.speed)}')
    print(f'strings  : manufacturer={safe(lambda: usb.util.get_string(dev, dev.iManufacturer))!r} '
          f'product={safe(lambda: usb.util.get_string(dev, dev.iProduct))!r} '
          f'serial={safe(lambda: usb.util.get_string(dev, dev.iSerialNumber))!r}')
    try:
        cfg = dev.get_active_configuration()
        for iface in cfg:
            print(f'interface {iface.bInterfaceNumber}: class {iface.bInterfaceClass:02x}'
                  f'/{iface.bInterfaceSubClass:02x}/{iface.bInterfaceProtocol:02x}')
            for ep in iface:
                direction = 'IN ' if ep.bEndpointAddress & 0x80 else 'OUT'
                print(f'  endpoint 0x{ep.bEndpointAddress:02x} {direction} '
                      f'{usb.util.endpoint_type(ep.bmAttributes)} max {ep.wMaxPacketSize}')
    except Exception as e:
        print(f'configuration: {e}')
    return 0


def send_line(dev, text, settle=0.2):
    payload = (text.rstrip('\n') + '\n').encode()
    dev.write(EP_OUT, payload, timeout=2000)
    say(f'sent {len(payload)} bytes: {text!r}')
    time.sleep(settle)


def stream(dev, log_path, idle_after=None, quiet=False):
    """Read EP_IN until the device goes away (or idle_after seconds of silence)."""
    log = None
    if log_path:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log = open(log_path, 'ab', buffering=0)
        say(f'logging to {log_path}')
    total = 0
    last_data = time.time()
    try:
        while True:
            try:
                data = dev.read(EP_IN, READ_SIZE, timeout=READ_TIMEOUT_MS)
            except usb.core.USBTimeoutError:
                if idle_after is not None and time.time() - last_data > idle_after:
                    say(f'no output for {idle_after}s, stopping')
                    return 0
                continue
            except usb.core.USBError as e:
                # ENODEV/ESHUTDOWN: the device reset (e.g. after 'edl')
                say(f'read stopped: {e}')
                return 4
            if not len(data):
                continue
            blob = bytes(data)
            total += len(blob)
            last_data = time.time()
            if log:
                log.write(blob)
            if not quiet:
                sys.stdout.write(blob.decode('utf-8', 'replace'))
                sys.stdout.flush()
            if idle_after is not None and total and time.time() - last_data > idle_after:
                say(f'no output for {idle_after}s, stopping')
                return 0
    finally:
        if log:
            log.close()
        say(f'{total} bytes total')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--vid', type=lambda s: int(s, 0), default=DEFAULT_VID)
    ap.add_argument('--pid', type=lambda s: int(s, 0), default=DEFAULT_PID)
    ap.add_argument('--serial', default=DEFAULT_SERIAL,
                    help='match this USB serial (empty string = any)')
    ap.add_argument('--wait', type=float, default=0, help='seconds to wait for enumeration')
    ap.add_argument('--log', type=Path, help='append the raw stream to this file')
    ap.add_argument('--send', action='append', metavar='LINE',
                    help='write a line to the kernel shell (repeatable), e.g. --send edl')
    ap.add_argument('--then-read', type=float, metavar='SECONDS', default=0,
                    help='after --send, keep reading this long (default: do not read)')
    ap.add_argument('--idle-after', type=float,
                    help='stop when no output arrives for this many seconds')
    ap.add_argument('--probe', action='store_true', help='describe the device and exit')
    ap.add_argument('--quiet', action='store_true', help='do not echo to stdout')
    args = ap.parse_args()

    dev = find(args.vid, args.pid, args.serial or None, args.wait)
    if dev is None:
        say(f'no device {args.vid:04x}:{args.pid:04x}'
            f'{f" serial {args.serial}" if args.serial else ""}'
            f'{f" within {args.wait}s" if args.wait else ""}. '
            'If the tablet is in 9008 (05c6:9008) or the kernel brought the '
            'console up as cdc_acm instead, this is the wrong transport.')
        return 3

    dev = open_device(dev)

    if args.probe:
        return probe(dev)

    if args.send:
        for line in args.send:
            send_line(dev, line)
        if args.then_read <= 0:
            return 0

    idle = args.idle_after if args.idle_after is not None else (
        args.then_read if args.then_read > 0 else None)
    return stream(dev, args.log, idle_after=idle, quiet=args.quiet)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)

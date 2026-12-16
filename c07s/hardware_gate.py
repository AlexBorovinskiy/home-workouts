"""Read-only local adapter checks for the c07s Chrome timing probe."""
import json
import os
from pathlib import Path
import platform
import re
import subprocess


class Blocked(Exception):
    """Only fixed, public error codes go to the report."""


def require(value, code):
    if not value:
        raise Blocked(code)


def adapters():
    """Return local display PCI pairs or exact Apple Silicon model names. No serials."""
    system = platform.system()
    if system == 'Linux':
        def number(d, name):
            return int((d / name).read_text().strip(), 16)
        return {(number(d, 'vendor'), number(d, 'device'))
                for d in Path('/sys/class/drm').glob('renderD*/device')
                if (d / 'vendor').is_file() and (d / 'device').is_file()
                and number(d, 'class') >> 16 == 3}
    if system == 'Windows':
        exe = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        ids = subprocess.check_output([
            str(exe), '-NoProfile', '-NonInteractive', '-Command',
            "Get-CimInstance Win32_VideoController -Filter 'ConfigManagerErrorCode = 0' "
            "| Select-Object -ExpandProperty PNPDeviceID"
        ], timeout=12, stderr=subprocess.DEVNULL)
        return {(int(v, 16), int(d, 16)) for v, d in
                re.findall(rb'PCI\\VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})', ids, re.I)}
    if system == 'Darwin':
        report = subprocess.check_output(['/usr/sbin/system_profiler', 'SPDisplaysDataType',
                                          '-json'], timeout=15, stderr=subprocess.DEVNULL)
        return {(0x106b, m['sppci_model'].lower())
                for m in json.loads(report)['SPDisplaysDataType']
                if re.fullmatch(r'Apple M\d+(?: Pro| Max| Ultra)?', m.get('sppci_model', ''))}
    return set()


SOFT = re.compile(r'swift.?shader|swangle|llvm.?pipe|soft.?pipe|lavapipe|swrast|software|'
                  r'microsoft basic|\bwarp\b|reference raster|virtual|vmware|virgl|'
                  r'parallels|remote desktop|unknown|unavailable|disabled|angle=none|\bnull\b|'
                  r'\bmock\b|gdi generic|mesa offscreen|osmesa', re.I)
FAMILY = {0x10de: r'\bnvidia\b.*\b(?:geforce|quadro|rtx|tesla)\b',
          0x1002: r'\b(?:amd|ati)\b.*\bradeon\b',
          0x8086: r'\bintel\b.*\b(?:uhd|hd|iris|arc|graphics)\b',
          0x106b: r'\bapple\b.*\bmetal\b.*\bapple m\d+'}
MODEL = re.compile(r'\b(?:rtx|gtx|gt|rx|pro|graphics|quadro|arc)\s*[a-z]?\d{3,4}(?:\s?(?:ti|super|xtx?|x))?\b')
BRANDS = {0x10de: r'nvidia', 0x1002: r'\bamd\b|\bati\b|advanced micro devices',
          0x8086: r'intel', 0x106b: r'apple'}


def check(info, processes, context, local):
    """Fail closed. A GPU process or an enabled flag alone is insufficient."""
    gpu = info.get('gpu') or {}
    aux = gpu.get('auxAttributes') or {}
    features = gpu.get('featureStatus') or {}
    devices = gpu.get('devices') or []
    device = devices[0] if devices else {}
    vendor, ident = device.get('vendorId'), device.get('deviceId')
    renderer = (context.get('renderer') or '').strip().lower()
    chrome = (aux.get('glRenderer') or '').strip().lower()
    command = info.get('commandLine', '').lower()
    require(renderer and chrome and context.get('version', '').startswith('WebGL 2.0')
            and context.get('context') and context.get('lost') is False, 'missing-live-webgl2')
    fields = [renderer, chrome, aux.get('glVendor'), aux.get('glImplementationParts'),
              device.get('vendorString'), device.get('deviceString'), device.get('driverVendor')]
    require(not any(SOFT.search(str(x)) for x in fields if x), 'software-or-unknown-renderer')
    impl = aux.get('glImplementationParts')
    require(not impl or re.search(r'd3d11|d3d12|opengl|metal|vulkan', impl, re.I), 'unrecognized-gl-backend')
    require('--disable-software-rasterizer' in command.split()
            and not re.search(r'--(?:enable-unsafe-swiftshader|ignore-gpu-blocklist|headless|no-sandbox|'
                              r'gpu-testing-|disable-gpu(?:\s|$|=|-compositing)|use-angle=\S*(?:swift|warp|null)|'
                              r'use-gl=\S*(?:swift|software))', command), 'unsafe-browser-flags')
    require(renderer == chrome and renderer.startswith('angle ('), 'chrome-viewer-mismatch')
    require(all(features.get(key) in ('enabled', 'enabled_on')
                for key in ('webgl', 'gpu_compositing', *(['webgl2'] if 'webgl2' in features else [])))
            and not aux.get('softwareRendering') and not aux.get('inProcessGpu'), 'non-accelerated-status')
    ids = [p.get('id') for p in processes.get('processInfo', []) if p.get('type', '').lower() == 'gpu']
    require(len(ids) == 1 and type(ids[0]) is int and ids[0] > 0, 'gpu-process-unconfirmed')
    require(vendor in FAMILY and re.search(FAMILY[vendor], renderer)
            and re.search(r'direct3d|d3d11|d3d12|opengl|metal|vulkan', renderer)
            and type(ident) is int and 0 < ident < 0xffff and device.get('active', True) is True,
            'unrecognized-adapter')
    model = (device.get('deviceString') or '').strip().lower()
    labels = ' '.join(str(v or '') for v in (device.get('vendorString'), model, aux.get('glVendor'), chrome))
    require(not any(re.search(pattern, labels, re.I) for v, pattern in BRANDS.items() if v != vendor),
            'conflicting-device-vendor')
    if vendor == 0x106b:
        require((vendor, model) in local and model == renderer.split('metal renderer: ')[-1].split(',')[0],
                'apple-model-mismatch')
        match = 'apple-model'
    else:
        require((vendor, ident) in local, 'os-adapter-mismatch')
        require(all(int(x, 16) == ident for x in re.findall(r'\b0x([0-9a-f]{4,8})\b', model))
                and set(MODEL.findall(model)).issubset(MODEL.findall(renderer)), 'conflicting-device-model')
        # With no inline PCI ID, require an unambiguous adapter and
        # a second model match in the CDP device descriptor.
        codes = re.findall(r'\b0x([0-9a-f]{4,8})\b', renderer)
        if codes:
            require({int(x, 16) for x in codes} == {ident}, 'renderer-device-id-mismatch')
            match = 'pci-and-renderer-id'
        else:
            require(sum(v == vendor for v, _ in local) == 1 and
                    sum(d.get('vendorId') == vendor for d in devices) == 1 and
                    MODEL.search(model),
                    'ambiguous-model')
            match = 'pci-and-unique-model'
    return ids[0], dict(vendorId=vendor, deviceId=ident, renderer=context['renderer'], match=match,
                        features={k: features.get(k) for k in ['webgl', 'webgl2', 'gpu_compositing']})

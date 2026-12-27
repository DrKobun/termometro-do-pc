"""Leitura de temperatura e uso da GPU e CPU no Windows."""

from __future__ import annotations

import csv
import io
import os
import platform
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import psutil


# Impede que janelas pretas do cmd pisquem ao executar comandos externos.
CREATE_NO_WINDOW = 0x08000000 if platform.system() == "Windows" else 0

AMD_CLI_PATHS = [
    Path(r"C:\Program Files\AMD\RyzenMasterSDK\AMDRyzenMasterCLI\bin-prebuilt\AMDRyzenMasterCLI.exe"),
]

_AMD_TEMP_RE = re.compile(
    r"GetCurrentTemperature\s+\.+\s+([0-9]+(?:[.,][0-9]+)?)\s*Celsius",
    re.IGNORECASE,
)
_AMD_CHTC_RE = re.compile(
    r"cHTC Current Value:\s*([0-9]+(?:[.,][0-9]+)?)\s*celsius",
    re.IGNORECASE,
)


@dataclass
class ComponentReading:
    """Resultado da leitura de um componente (GPU ou CPU)."""

    name: str
    temp_c: Optional[float]
    usage_pct: Optional[float]
    fan_pct: Optional[float] = None
    source: str = ""
    note: str = ""


def _run_silent(
    cmd: list[str],
    timeout: float = 4.0,
    cwd: Optional[str] = None,
) -> Optional[str]:
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            creationflags=CREATE_NO_WINDOW,
            encoding="utf-8",
            errors="ignore",
        )
        if completed.returncode != 0 and not completed.stdout:
            return None
        return (completed.stdout or "").strip()
    except (FileNotFoundError, subprocess.SubprocessError, OSError):
        return None


def _read_nvidia_gpu() -> Optional[ComponentReading]:
    output = _run_silent(
        [
            "nvidia-smi",
            "--query-gpu=name,temperature.gpu,utilization.gpu,fan.speed",
            "--format=csv,noheader,nounits",
        ],
        timeout=3.0,
    )
    if not output:
        return None

    first_line = output.splitlines()[0]
    row = next(csv.reader(io.StringIO(first_line)), None)
    if not row or len(row) < 3:
        return None

    def _parse_float(value: str) -> Optional[float]:
        value = value.strip()
        if not value or value.upper() in {"N/A", "[NOT SUPPORTED]", "NA"}:
            return None
        try:
            return float(value)
        except ValueError:
            return None

    name = row[0].strip()
    temp_c = _parse_float(row[1])
    usage_pct = _parse_float(row[2])
    fan_pct = _parse_float(row[3]) if len(row) > 3 else None

    return ComponentReading(
        name=name,
        temp_c=temp_c,
        usage_pct=usage_pct,
        fan_pct=fan_pct,
        source="NVIDIA",
    )


def _find_amd_cli() -> Optional[Path]:
    for candidate in AMD_CLI_PATHS:
        if candidate.is_file():
            return candidate
    return None


def _read_amd_ryzen_master_temp() -> Optional[float]:
    """Lê a temperatura real da CPU AMD via AMDRyzenMasterCLI (sem precisar do LibreHardwareMonitor)."""
    cli = _find_amd_cli()
    if cli is None:
        return None

    output = _run_silent(
        [str(cli), "-A", "GetPMTableData"],
        timeout=5.0,
        cwd=str(cli.parent),
    )
    if not output:
        return None

    for pattern in (_AMD_TEMP_RE, _AMD_CHTC_RE):
        match = pattern.search(output)
        if match:
            try:
                val = float(match.group(1).replace(",", "."))
                if 0.0 < val < 125.0:
                    return val
            except ValueError:
                continue
    return None


def _read_wmi_temp_from_monitor(namespace: str) -> Optional[float]:
    """Fallback: lê temperatura de CPU exposta por LibreHardwareMonitor ou OpenHardwareMonitor."""
    script = (
        f"$s = Get-CimInstance -Namespace '{namespace}' -ClassName Sensor -ErrorAction SilentlyContinue "
        "| Where-Object { $_.SensorType -eq 'Temperature' -and $_.Parent -match 'cpu' }; "
        "if ($s) { "
        "$pref = $s | Where-Object { $_.Name -match 'Package|Tctl/Tdie|Tdie|Core \\(Tctl' } | Select-Object -First 1; "
        "if (-not $pref) { $pref = $s | Select-Object -First 1 }; "
        "$pref.Value "
        "}"
    )
    output = _run_silent(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        timeout=4.0,
    )
    if not output:
        return None
    try:
        val = float(output.replace(",", ".").splitlines()[0].strip())
        if 0.0 < val < 125.0:
            return val
    except ValueError:
        return None
    return None


def _read_acpi_thermal_zone() -> Optional[float]:
    """Fallback para notebooks e placas-mãe que expõem MSAcpi_ThermalZoneTemperature."""
    script = (
        "$t = Get-CimInstance -Namespace 'root/wmi' -ClassName MSAcpi_ThermalZoneTemperature "
        "-ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty CurrentTemperature; "
        "if ($t) { [math]::Round(($t / 10) - 273.15, 1) }"
    )
    output = _run_silent(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        timeout=4.0,
    )
    if not output:
        return None
    try:
        val = float(output.replace(",", ".").splitlines()[0].strip())
        if 0.0 < val < 125.0:
            return val
    except ValueError:
        return None
    return None


def is_admin() -> bool:
    if platform.system() != "Windows":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_cpu_name() -> str:
    """Obtém o nome amigável do processador."""
    output = _run_silent(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "(Get-CimInstance -ClassName Win32_Processor | Select-Object -First 1 -ExpandProperty Name).Trim()",
        ],
        timeout=4.0,
    )
    if output:
        return output.splitlines()[0].strip()
    return platform.processor() or "Processador"


def read_gpu(cached_name: str = "Placa de Vídeo") -> ComponentReading:
    """Lê a temperatura e uso da placa de vídeo."""
    reading = _read_nvidia_gpu()
    if reading is not None:
        return reading

    return ComponentReading(
        name=cached_name,
        temp_c=None,
        usage_pct=None,
        source="",
        note="Não foi possível encontrar um sensor de placa de vídeo compatível.",
    )


def read_cpu(cached_name: str = "Processador") -> ComponentReading:
    """Lê a temperatura (sem precisar do LibreHardwareMonitor) e o uso atual da CPU."""
    usage_pct = psutil.cpu_percent(interval=None)

    # 1. Leitura nativa direta da AMD (Ryzen Master SDK) — não exige LibreHardwareMonitor.
    amd_temp = _read_amd_ryzen_master_temp()
    if amd_temp is not None:
        return ComponentReading(
            name=cached_name,
            temp_c=amd_temp,
            usage_pct=usage_pct,
            source="AMD Ryzen Master",
        )

    # 2. Fallbacks caso o SDK AMD não esteja presente ou não haja privilégio de admin.
    for namespace, label in (
        ("root/LibreHardwareMonitor", "LibreHardwareMonitor"),
        ("root/OpenHardwareMonitor", "OpenHardwareMonitor"),
    ):
        temp = _read_wmi_temp_from_monitor(namespace)
        if temp is not None:
            return ComponentReading(
                name=cached_name,
                temp_c=temp,
                usage_pct=usage_pct,
                source=label,
            )

    acpi_temp = _read_acpi_thermal_zone()
    if acpi_temp is not None:
        return ComponentReading(
            name=cached_name,
            temp_c=acpi_temp,
            usage_pct=usage_pct,
            source="Windows ACPI",
        )

    if _find_amd_cli() is not None and not is_admin():
        note = "Abra pelo 'Iniciar Termometro.bat' (como Administrador) para ler a temperatura da CPU."
    else:
        note = "O Windows bloqueou o sensor de temperatura do processador."

    return ComponentReading(
        name=cached_name,
        temp_c=None,
        usage_pct=usage_pct,
        source="",
        note=note,
    )

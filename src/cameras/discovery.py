"""Zero-Touch CCTV Camera Auto-Discovery and Enterprise Multi-Camera Batch Ingestion Engine.

Designed for high-density military and enterprise deployments (e.g. LGITE Institute).
Supports:
1. ONVIF WS-Discovery (UDP Multicast on 239.255.255.250:3702)
2. Asynchronous Subnet RTSP Scanner (Ports 554, 8554, 8000)
3. Direct Hardware USB/Webcam Enumeration
4. Bulk NVR / DVR Multi-Channel Generation (1 to 64+ Channels for Hikvision, Dahua, Uniview)
5. Automatic Tactical GPS Grid & Radar FOV Calculations
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
import logging
import math
import re
import socket
import time
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

import cv2

logger = logging.getLogger(__name__)

# Standard ONVIF WS-Discovery Probe XML
WS_DISCOVERY_PROBE = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<Envelope xmlns:tds="http://www.onvif.org/ver10/device/wsdl" '
    'xmlns="http://www.w3.org/2003/05/soap-envelope">'
    '<Header>'
    '<wsa:MessageID xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing">'
    'uuid:66f91f1a-b6d3-4fae-9d0d-e21b7ff3e19a'
    '</wsa:MessageID>'
    '<wsa:To xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing">'
    'urn:schemas-xmlsoap-org:ws:2005:04:discovery'
    '</wsa:To>'
    '<wsa:Action xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing">'
    'http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe'
    '</wsa:Action>'
    '</Header>'
    '<Body>'
    '<Probe xmlns="http://schemas.xmlsoap.org/ws/2005/04/discovery">'
    '<Types>tds:Device</Types>'
    '</Probe>'
    '</Body>'
    '</Envelope>'
).encode("utf-8")


@dataclass
class DiscoveredCamera:
    """Discovered or synthesized CCTV camera device with tactical GPS metadata."""

    id: str
    name: str
    ip_address: str
    port: int
    brand: str  # HIKVISION, DAHUA, UNIVIEW, ONVIF_GENERIC, USB_WEBCAM
    stream_url: str
    sub_stream_url: str = ""
    discovery_method: str = "ONVIF"  # ONVIF, RTSP_SCAN, NVR_BULK, USB_PROBE
    is_online: bool = True
    channel_number: Optional[int] = None
    gps_latitude: float = 33.6844
    gps_longitude: float = 73.0479
    azimuth_deg: float = 0.0  # Compass heading: 0=North, 90=East, 180=South, 270=West
    fov_deg: float = 90.0  # Field of View cone angle in degrees
    range_meters: float = 65.0  # Effective optical surveillance range
    location_label: str = "Perimeter Sector"
    resolution: str = "1920x1080"
    fps: float = 25.0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CCTVDiscoveryEngine:
    """Orchestrates network discovery, hardware enumeration, and high-density NVR channel generation."""

    def __init__(self, base_lat: float = 33.6844, base_lon: float = 73.0479) -> None:
        self.base_lat = base_lat
        self.base_lon = base_lon

    def get_local_ip(self) -> str:
        """Resolve primary local IP address of host system."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    def discover_usb_cameras(self, max_devices: int = 4) -> List[DiscoveredCamera]:
        """Enumerate local direct hardware webcams and USB capture devices."""
        discovered: List[DiscoveredCamera] = []
        for idx in range(max_devices):
            try:
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else cv2.CAP_ANY)
                if cap.isOpened():
                    ret, frame = cap.read()
                    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
                    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 480
                    fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
                    cap.release()

                    cam_id = f"cam-usb-{idx}"
                    discovered.append(
                        DiscoveredCamera(
                            id=cam_id,
                            name=f"Direct USB Camera {idx} ({w}x{h})",
                            ip_address="127.0.0.1",
                            port=idx,
                            brand="USB_DIRECT",
                            stream_url=str(idx),
                            sub_stream_url="",
                            discovery_method="USB_PROBE",
                            is_online=bool(ret),
                            channel_number=idx,
                            gps_latitude=self.base_lat,
                            gps_longitude=self.base_lon,
                            azimuth_deg=float((idx * 90) % 360),
                            fov_deg=85.0,
                            range_meters=25.0,
                            location_label=f"Command Center USB Port {idx}",
                            resolution=f"{w}x{h}",
                            fps=fps if 10.0 <= fps <= 60.0 else 30.0,
                        )
                    )
            except Exception as e:
                logger.debug("USB probe error on index %d: %s", idx, e)
        return discovered

    def discover_onvif_multicast(self, timeout_seconds: float = 2.0) -> List[DiscoveredCamera]:
        """Broadcast WS-Discovery probe across UDP multicast 239.255.255.250:3702."""
        discovered: List[DiscoveredCamera] = []
        multicast_group = "239.255.255.250"
        multicast_port = 3702

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.settimeout(timeout_seconds)

        try:
            sock.sendto(WS_DISCOVERY_PROBE, (multicast_group, multicast_port))
            start_time = time.time()
            seen_ips = set()

            while time.time() - start_time < timeout_seconds:
                try:
                    data, addr = sock.recvfrom(65535)
                    ip_address = addr[0]
                    if ip_address in seen_ips:
                        continue
                    seen_ips.add(ip_address)

                    xml_str = data.decode("utf-8", errors="ignore")
                    brand = "ONVIF_GENERIC"
                    if "hikvision" in xml_str.lower():
                        brand = "HIKVISION"
                    elif "dahua" in xml_str.lower():
                        brand = "DAHUA"
                    elif "axis" in xml_str.lower():
                        brand = "AXIS"
                    elif "uniview" in xml_str.lower():
                        brand = "UNIVIEW"

                    cam_idx = len(discovered) + 1
                    cam_id = f"cam-onvif-{ip_address.replace('.', '-')}"
                    stream_url = f"rtsp://admin:admin123@{ip_address}:554/live"

                    discovered.append(
                        DiscoveredCamera(
                            id=cam_id,
                            name=f"{brand} IP Camera ({ip_address})",
                            ip_address=ip_address,
                            port=554,
                            brand=brand,
                            stream_url=stream_url,
                            sub_stream_url=f"rtsp://admin:admin123@{ip_address}:554/sub",
                            discovery_method="ONVIF",
                            is_online=True,
                            channel_number=cam_idx,
                            gps_latitude=self.base_lat + (cam_idx * 0.0003),
                            gps_longitude=self.base_lon + (cam_idx * 0.0004),
                            azimuth_deg=float((cam_idx * 45) % 360),
                            fov_deg=90.0,
                            range_meters=70.0,
                            location_label=f"Facility Sector {cam_idx}",
                            details={"raw_xml_snippet": xml_str[:300]},
                        )
                    )
                except socket.timeout:
                    break
                except Exception as e:
                    logger.debug("ONVIF response decode note: %s", e)
        except Exception as e:
            logger.warning("ONVIF WS-Discovery send failed: %s", e)
        finally:
            sock.close()

        return discovered

    def scan_subnet_rtsp(
        self,
        subnet_prefix: Optional[str] = None,
        ports: List[int] = [554, 8554],
        max_hosts: int = 50,
        timeout: float = 0.35,
    ) -> List[DiscoveredCamera]:
        """Asynchronously probe IP range for active RTSP ports."""
        discovered: List[DiscoveredCamera] = []

        if not subnet_prefix:
            local_ip = self.get_local_ip()
            parts = local_ip.split(".")
            if len(parts) == 4 and parts[0] != "127":
                subnet_prefix = f"{parts[0]}.{parts[1]}.{parts[2]}"
            else:
                subnet_prefix = "192.168.1"

        def _check_host(ip: str, port: int) -> Optional[int]:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            try:
                result = s.connect_ex((ip, port))
                s.close()
                return port if result == 0 else None
            except Exception:
                return None

        tasks = []
        with ThreadPoolExecutor(max_workers=30) as executor:
            future_to_meta = {}
            for host_num in range(1, min(max_hosts + 1, 255)):
                ip = f"{subnet_prefix}.{host_num}"
                for p in ports:
                    f = executor.submit(_check_host, ip, p)
                    future_to_meta[f] = (ip, p)

            for f, (ip, port) in future_to_meta.items():
                res_port = f.result()
                if res_port:
                    idx = len(discovered) + 1
                    cam_id = f"cam-scan-{ip.replace('.', '-')}"
                    discovered.append(
                        DiscoveredCamera(
                            id=cam_id,
                            name=f"RTSP Streamer ({ip}:{port})",
                            ip_address=ip,
                            port=port,
                            brand="GENERIC_RTSP",
                            stream_url=f"rtsp://admin:admin123@{ip}:{port}/live",
                            sub_stream_url=f"rtsp://admin:admin123@{ip}:{port}/sub",
                            discovery_method="RTSP_SCAN",
                            is_online=True,
                            channel_number=idx,
                            gps_latitude=self.base_lat + (idx * 0.0002),
                            gps_longitude=self.base_lon + (idx * 0.0003),
                            azimuth_deg=float((idx * 30) % 360),
                            fov_deg=85.0,
                            range_meters=60.0,
                            location_label=f"Perimeter Post #{idx}",
                        )
                    )

        return discovered

    def generate_nvr_channels(
        self,
        nvr_ip: str,
        port: int = 554,
        channel_count: int = 40,
        username: str = "admin",
        password: str = "admin123",
        brand: str = "HIKVISION",
        start_channel: int = 1,
    ) -> List[DiscoveredCamera]:
        """Generate high-density RTSP channels for enterprise 16/32/64-channel NVR arrays (e.g. LGITE)."""
        cameras: List[DiscoveredCamera] = []
        brand_upper = brand.upper()

        auth_str = f"{username}:{password}@" if username else ""

        # Compass angle step to encircle facility perimeter
        angle_step = 360.0 / max(channel_count, 1)
        radius_offset = 0.0012  # approx 130 meters perimeter radius

        for ch in range(start_channel, start_channel + channel_count):
            cam_idx = ch
            cam_id = f"cam-{cam_idx:02d}"

            # Brand-specific URL syntax
            if "DAHUA" in brand_upper:
                main_url = f"rtsp://{auth_str}{nvr_ip}:{port}/cam/realmonitor?channel={ch}&subtype=0"
                sub_url = f"rtsp://{auth_str}{nvr_ip}:{port}/cam/realmonitor?channel={ch}&subtype=1"
            elif "UNIVIEW" in brand_upper:
                main_url = f"rtsp://{auth_str}{nvr_ip}:{port}/unicast/c{ch}/s0/live"
                sub_url = f"rtsp://{auth_str}{nvr_ip}:{port}/unicast/c{ch}/s1/live"
            else:
                # Default Hikvision standard
                main_url = f"rtsp://{auth_str}{nvr_ip}:{port}/Streaming/Channels/{ch}01"
                sub_url = f"rtsp://{auth_str}{nvr_ip}:{port}/Streaming/Channels/{ch}02"

            # Compute perimeter GPS coordinates around facility center
            angle_rad = math.radians((ch - 1) * angle_step)
            lat = self.base_lat + (radius_offset * math.cos(angle_rad))
            lon = self.base_lon + (radius_offset * math.sin(angle_rad) * 1.2)
            azimuth = float(((ch - 1) * angle_step) % 360)

            # Realistic sector naming
            if azimuth < 45 or azimuth >= 315:
                sector = f"North Perimeter Gate Ch-{ch:02d}"
            elif 45 <= azimuth < 135:
                sector = f"East Perimeter Wall Ch-{ch:02d}"
            elif 135 <= azimuth < 225:
                sector = f"South Depot Perimeter Ch-{ch:02d}"
            else:
                sector = f"West Access Boundary Ch-{ch:02d}"

            cameras.append(
                DiscoveredCamera(
                    id=cam_id,
                    name=f"LGITE Sector {ch:02d} ({brand_upper})",
                    ip_address=nvr_ip,
                    port=port,
                    brand=brand_upper,
                    stream_url=main_url,
                    sub_stream_url=sub_url,
                    discovery_method="NVR_BULK",
                    is_online=True,
                    channel_number=ch,
                    gps_latitude=round(lat, 6),
                    gps_longitude=round(lon, 6),
                    azimuth_deg=round(azimuth, 1),
                    fov_deg=85.0 if ch % 2 == 0 else 110.0,
                    range_meters=75.0 if ch % 3 != 0 else 120.0,
                    location_label=sector,
                    resolution="1920x1080",
                    fps=25.0,
                    details={
                        "nvr_ip": nvr_ip,
                        "channel": ch,
                        "nvr_port": port,
                        "brand": brand_upper,
                    },
                )
            )

        return cameras


# Global Singleton Discovery Engine instance
discovery_engine = CCTVDiscoveryEngine()

import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from crowd_density_engine import CrowdDensityEngine


TRAFFIC_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<TrafficData>
  <Record>
    <Latitude>22.302</Latitude>
    <Longitude>114.170</Longitude>
    <Speed>18</Speed>
    <RoadType>urban</RoadType>
  </Record>
  <Record>
    <Latitude>22.310</Latitude>
    <Longitude>114.165</Longitude>
    <Speed>62</Speed>
    <RoadType>express</RoadType>
  </Record>
</TrafficData>
"""

INCIDENT_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<Incidents>
  <Incident>
    <Status>Active</Status>
    <Description>主干道封闭</Description>
    <Latitude>22.305</Latitude>
    <Longitude>114.168</Longitude>
  </Incident>
  <Incident>
    <Status>Inactive</Status>
    <Description>单线封闭</Description>
    <Latitude>22.325</Latitude>
    <Longitude>114.190</Longitude>
  </Incident>
</Incidents>
"""


def main() -> int:
    engine = CrowdDensityEngine(poll_interval_s=300)
    traffic = engine._parse_traffic_xml(TRAFFIC_SAMPLE)
    incidents = engine._parse_incident_xml(INCIDENT_SAMPLE)
    engine._traffic = traffic
    engine._incidents = incidents

    lat = float(os.getenv("TARGET_LAT", "22.304"))
    lng = float(os.getenv("TARGET_LNG", "114.168"))

    risk = engine.get_risk(lat=lat, lng=lng)
    print("[offline] crowd risk:", risk)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


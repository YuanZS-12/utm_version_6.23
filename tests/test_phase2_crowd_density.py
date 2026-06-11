from crowd_density_engine import CrowdDensityEngine, HOLIDAY_CROWD_SCORE


TRAFFIC_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<TrafficData>
  <Record>
    <Latitude>22.302</Latitude>
    <Longitude>114.170</Longitude>
    <Speed>25</Speed>
    <RoadType>urban</RoadType>
  </Record>
  <Record>
    <Latitude>22.500</Latitude>
    <Longitude>114.500</Longitude>
    <Speed>10</Speed>
    <RoadType>urban</RoadType>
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
    <Latitude>22.305</Latitude>
    <Longitude>114.168</Longitude>
  </Incident>
</Incidents>
"""


ICAL_SAMPLE = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART;VALUE=DATE:20260611
SUMMARY:Public Holiday
END:VEVENT
BEGIN:VEVENT
DTSTART:20261225T000000
SUMMARY:Christmas
END:VEVENT
END:VCALENDAR
"""


def test_crowd_xml_parsing_and_risk_formula() -> None:
    engine = CrowdDensityEngine()
    engine._traffic = engine._parse_traffic_xml(TRAFFIC_SAMPLE)
    engine._incidents = engine._parse_incident_xml(INCIDENT_SAMPLE)

    risk = engine.get_risk(lat=22.304, lng=114.168, date_yyyymmdd="20260610")

    assert len(engine._traffic) == 2
    assert len(engine._incidents) == 1
    assert risk["nearest_speed_kph"] == 25.0
    assert risk["freeflow_kph"] == 50.0
    assert risk["congestion_score"] == 50.0
    assert risk["incident_score"] > 70.0
    assert risk["holiday_score"] == 0.0
    assert risk["risk_crowd"] > 45.0


def test_holiday_ical_parsing_and_holiday_score() -> None:
    engine = CrowdDensityEngine()
    holidays = engine._parse_holiday_ical(ICAL_SAMPLE)

    assert "20260611" in holidays
    assert "20261225" in holidays

    engine._holiday_dates = holidays
    risk = engine.get_risk(lat=22.304, lng=114.168, date_yyyymmdd="20260611")

    assert risk["is_holiday"] == 1.0
    assert risk["holiday_score"] == HOLIDAY_CROWD_SCORE
    assert risk["risk_crowd"] == 4.0

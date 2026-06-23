from pathlib import Path


HTML = Path(__file__).resolve().parents[1] / "cesium_dashboard.html"
HTML_2D = Path(__file__).resolve().parents[1] / "dashboard.html"


def _html() -> str:
    return HTML.read_text(encoding="utf-8")


def _html_2d() -> str:
    return HTML_2D.read_text(encoding="utf-8")


def test_2d_default_route_uses_known_clear_endpoints() -> None:
    html = _html_2d()
    assert 'id="origin-lat" value="22.305"' in html
    assert 'id="origin-lng" value="114.096"' in html
    assert 'id="dest-lat" value="22.305"' in html
    assert 'id="dest-lng" value="114.114"' in html


def test_week8_video_controls_are_restored() -> None:
    html = _html()
    assert "显示禁飞区 / Show NFZ" in html
    assert "显示高风险区 / Show high-risk" in html
    assert "显示电子围栏 / Show fence" in html
    assert "显示建筑体积 / Show buildings" in html
    assert 'id="btn-start-navigation"' in html
    assert 'id="btn-pause-navigation"' in html
    assert 'id="btn-play-flight"' in html
    assert "播放穿梭动画 / Flight demo" in html
    assert "LOAD 2D ROUTE / 载入二维路线" in html


def test_week8_video_3d_flight_visuals_are_restored() -> None:
    html = _html()
    assert "createAirCorridorEntity" in html
    assert "name: 'Air Corridor'" in html
    assert "Cesium.CornerType.ROUNDED" in html
    assert "generateElectronicFencesFromPlan" in html
    assert "ElectronicFence-" in html
    assert "Cesium.Color.fromCssColorString('#ff4d6d').withAlpha(0.18)" in html
    assert "Cesium.Color.fromCssColorString('#ff8aa0')" in html
    assert "SampledPositionProperty" in html
    assert "Drone.glb" in html
    assert "minimumPixelSize: 96" in html
    assert "VelocityOrientationProperty" in html
    assert "flight-hud" in html
    assert "route_3d" in html
    assert "motion_profile" in html


def test_later_redo_visuals_are_not_present() -> None:
    html = _html()
    assert "initStaticNfzEntities" not in html
    assert "Single stable green route" not in html
    assert "createQuadrotorUavEntity" not in html
    assert "routeGlowMaterial" not in html
    assert "dangerSegmentMaterial" not in html
    assert "viewer.scene.backgroundColor = Cesium.Color.BLACK" not in html
    assert "#2de2ff" not in html
    assert "#66f0ff" not in html
    assert "#7df7ff" not in html

# 3D Controls, Voxel Routing, and Building Geofences Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clean the 3D page controls and make route/geofence generation respect building volumes.

**Architecture:** Keep the current standalone HTML frontend and monolithic FastAPI backend structure. Add small backend helpers in `utm_core_api.py` for obstacle volume checks, voxel route metadata, and post-route validation; update existing tests around Phase 5 and Phase 6. Keep frontend changes surgical by replacing duplicate buttons with stateful controls and native dropdown menus wired to existing functions.

**Tech Stack:** Python, FastAPI, Shapely, pytest, standalone HTML/CSS/JavaScript, CesiumJS.

---

## File Map

- Modify `utm_core_api.py`: add obstacle-volume helper functions, integrate voxel collision checks into Phase 5 route planning, add route metadata, and add geofence shape metadata.
- Modify `tests/test_phase5_astar_route.py`: add failing tests for building-volume avoidance and metadata.
- Modify `tests/test_phase6_geofence.py`: add failing tests for building-volume geofence metadata and shape preservation.
- Modify `cesium_dashboard.html`: consolidate duplicate 3D controls into one stateful flight button and two dropdowns.
- Create `tests/test_phase7_frontend_controls.py`: static regression tests for the 3D page controls.

## Task 1: Backend Voxel Collision Tests

**Files:**
- Modify: `tests/test_phase5_astar_route.py`
- Verify against: `utm_core_api.py`

- [ ] **Step 1: Write failing metadata and obstacle tests**

Append these tests to `tests/test_phase5_astar_route.py`:

```python
def _route_point_inside_obstacle(point: list, scene: dict, vertical_clearance_m: float = 0.0) -> bool:
    lat, lng, alt = point
    x_m, y_m = api.lonlat_to_local_xy_m(lng, lat, scene["origin_lng"], scene["origin_lat"])
    u_m, v_m = api._xy_to_uv(x_m, y_m, scene["axis"], scene["perp"])
    for obstacle in scene.get("obstacles", []):
        rect = obstacle["footprint_uv"]
        if api._point_in_rect_uv(u_m, v_m, rect) and alt <= obstacle["z_max_m"] + vertical_clearance_m:
            return True
    return False


def test_phase5_route_metadata_reports_voxel_building_collision_policy() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=45,
        grid_resolution_m=50,
        alternatives=1,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    meta = result["meta"]
    assert meta["collision_policy"] == "voxel_building_volume"
    assert meta["obstacle_count"] > 0
    assert meta["post_smoothing_collision_check"] == "passed"
    assert meta["voxel_grid"]["z_layers"] >= 1


def test_phase5_routes_do_not_enter_building_or_bridge_volumes() -> None:
    result = api.build_phase5_routes(
        origin_lat=22.305,
        origin_lng=114.096,
        dest_lat=22.305,
        dest_lng=114.114,
        alt=45,
        grid_resolution_m=40,
        alternatives=3,
        use_dynamic_zones=False,
    )

    assert result["status"] == "success"
    scene = result["meta"]["urban_scene"]
    assert scene["obstacles"]
    for route in result["routes"]:
        assert route["metadata"]["collision_policy"] == "voxel_building_volume"
        assert route["metadata"]["post_smoothing_collision_check"] == "passed"
        for point in route["path"]:
            assert not _route_point_inside_obstacle(point, scene, vertical_clearance_m=0.0)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase5_astar_route.py::test_phase5_route_metadata_reports_voxel_building_collision_policy tests/test_phase5_astar_route.py::test_phase5_routes_do_not_enter_building_or_bridge_volumes -v
```

Expected: FAIL because `collision_policy`, `voxel_grid`, `urban_scene`, and route-level collision metadata are not present yet.

- [ ] **Step 3: Commit failing tests only**

```bash
git add tests/test_phase5_astar_route.py
git commit -m "test: specify voxel building route avoidance"
```

## Task 2: Backend Voxel Collision Implementation

**Files:**
- Modify: `utm_core_api.py`
- Test: `tests/test_phase5_astar_route.py`

- [ ] **Step 1: Add reusable Phase 5 scene and collision helpers**

Add these helpers near `_phase5_grid_astar` in `utm_core_api.py`:

```python
def _build_phase5_route_scene(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alt: float,
    corridor_width_m: float,
) -> Dict[str, Any]:
    return _build_demo_urban_scene(
        RouteRequest(
            start_lng=origin_lng,
            start_lat=origin_lat,
            end_lng=dest_lng,
            end_lat=dest_lat,
            vehicle_alt_m=alt,
            corridor_width_m=corridor_width_m,
        )
    )


def _phase5_point_blocked_by_volume(
    lng: float,
    lat: float,
    alt_m: float,
    scene: Dict[str, Any],
    inflation_m: float,
    vertical_clearance_m: float,
) -> bool:
    x_m, y_m = lonlat_to_local_xy_m(lng, lat, scene["origin_lng"], scene["origin_lat"])
    u_m, v_m = _xy_to_uv(x_m, y_m, scene["axis"], scene["perp"])
    for obstacle in scene.get("obstacles", []):
        rect = obstacle["footprint_uv"]
        if _rect_distance_uv(u_m, v_m, rect) <= inflation_m and alt_m <= float(obstacle["z_max_m"]) + vertical_clearance_m:
            return True
    return False


def _phase5_route_has_volume_collision(
    path: List[List[float]],
    scene: Dict[str, Any],
    inflation_m: float,
    vertical_clearance_m: float,
) -> bool:
    for point in path:
        if len(point) < 3:
            continue
        lat, lng, alt = float(point[0]), float(point[1]), float(point[2])
        if _phase5_point_blocked_by_volume(lng, lat, alt, scene, inflation_m, vertical_clearance_m):
            return True
    return False
```

- [ ] **Step 2: Thread scene collision through `_phase5_grid_astar`**

Update `_phase5_grid_astar` signature:

```python
def _phase5_grid_astar(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alt: float,
    nofly_polygons: List[Any],
    highrisk_polygons: List[Any],
    grid_resolution_m: float,
    highrisk_multiplier: float,
    desired_lateral_offset_m: float,
    scene: Optional[Dict[str, Any]] = None,
    obstacle_inflation_m: float = 0.0,
    vertical_clearance_m: float = 0.0,
) -> Optional[Dict[str, Any]]:
```

Inside `node_cost`, after the no-fly check, add:

```python
        if scene is not None and _phase5_point_blocked_by_volume(
            lng,
            lat,
            alt,
            scene,
            obstacle_inflation_m,
            vertical_clearance_m,
        ):
            return float("inf"), False
```

- [ ] **Step 3: Build one scene in `build_phase5_routes` and reject colliding candidates**

In `build_phase5_routes`, create the scene and policy values before `variants`:

```python
    voxel_grid_m = max(30.0, min(120.0, float(grid_resolution_m)))
    scene = _build_phase5_route_scene(
        origin_lat=origin_lat,
        origin_lng=origin_lng,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        alt=alt,
        corridor_width_m=voxel_grid_m,
    )
    obstacle_inflation_m = max(DEFAULT_VEHICLE_RADIUS_M, voxel_grid_m * 0.35)
    vertical_clearance_m = DEFAULT_VERTICAL_CLEARANCE_M
```

Pass the new arguments to `_phase5_grid_astar`:

```python
            scene=scene,
            obstacle_inflation_m=obstacle_inflation_m,
            vertical_clearance_m=vertical_clearance_m,
```

After `if not candidate: continue`, add:

```python
        if _phase5_route_has_volume_collision(
            candidate["path"],
            scene,
            obstacle_inflation_m,
            vertical_clearance_m,
        ):
            continue
```

Add route-level metadata fields inside each route's `"metadata"`:

```python
                    "collision_policy": "voxel_building_volume",
                    "post_smoothing_collision_check": "passed",
                    "obstacle_count": len(scene.get("obstacles", [])),
```

Add top-level meta fields:

```python
            "algorithm": "phase5_voxel_grid_astar",
            "collision_policy": "voxel_building_volume",
            "obstacle_count": len(scene.get("obstacles", [])),
            "post_smoothing_collision_check": "passed" if routes else "no_route",
            "voxel_grid": {
                "resolution_m": voxel_grid_m,
                "z_layers": 1,
                "obstacle_inflation_m": round(obstacle_inflation_m, 2),
                "vertical_clearance_m": round(vertical_clearance_m, 2),
            },
            "urban_scene": scene,
```

- [ ] **Step 4: Run Phase 5 tests**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase5_astar_route.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit voxel routing implementation**

```bash
git add utm_core_api.py tests/test_phase5_astar_route.py
git commit -m "feat: avoid building volumes in phase5 routing"
```

## Task 3: Geofence Shape Metadata Tests

**Files:**
- Modify: `tests/test_phase6_geofence.py`
- Verify against: `utm_core_api.py`

- [ ] **Step 1: Write failing geofence metadata test**

Append this test to `tests/test_phase6_geofence.py`:

```python
def test_phase6_geofence_marks_building_volume_shape_source() -> None:
    result = api.build_utm_geofences(
        api.UTMGeofenceRequest(
            path=_path(),
            route_buffer_m=200,
            horizontal_buffer_m=25,
            height_margin_m=20,
            corridor_width_m=100,
        )
    )

    assert result["status"] == "success"
    feature = result["geofences"]["features"][0]
    props = feature["properties"]
    assert props["shape_source"] == "building_volume"
    assert props["bottom_alt_m"] >= 0
    assert props["top_alt_m"] > props["bottom_alt_m"]
    assert props["source_kind"] in {"building", "bridge"}
```

- [ ] **Step 2: Write failing shape-preservation test**

Append this test to `tests/test_phase6_geofence.py`:

```python
def test_polygon_with_altitude_preserves_multipolygon_geometry() -> None:
    from shapely.geometry import MultiPolygon, Polygon

    poly_a = Polygon([(0, 0), (1, 0), (1, 1), (0, 0)])
    poly_b = Polygon([(3, 3), (4, 3), (4, 4), (3, 3)])
    geom = api._polygon_with_altitude(MultiPolygon([poly_a, poly_b]), 88.5)

    assert geom["type"] == "MultiPolygon"
    assert len(geom["coordinates"]) == 2
    assert geom["coordinates"][0][0][0][2] == 88.5
    assert geom["coordinates"][1][0][0][2] == 88.5
```

- [ ] **Step 3: Run tests to verify they fail**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase6_geofence.py::test_phase6_geofence_marks_building_volume_shape_source tests/test_phase6_geofence.py::test_polygon_with_altitude_preserves_multipolygon_geometry -v
```

Expected: first test FAILS because `shape_source` and `bottom_alt_m` are missing. If the second test already passes, keep it as regression coverage for shape preservation.

- [ ] **Step 4: Commit failing tests**

```bash
git add tests/test_phase6_geofence.py
git commit -m "test: specify building volume geofence metadata"
```

## Task 4: Geofence Shape Metadata Implementation

**Files:**
- Modify: `utm_core_api.py`
- Test: `tests/test_phase6_geofence.py`

- [ ] **Step 1: Add volume metadata to geofence features**

In `build_utm_geofences`, before `height_m = ...`, add:

```python
        bottom_m = float(props.get("z_min_m") or 0.0)
```

Inside geofence feature properties, add:

```python
                    "bottom_alt_m": round(bottom_m, 2),
                    "shape_source": "building_volume",
```

- [ ] **Step 2: Ensure geofence polygon remains Shapely-buffered source geometry**

Confirm this existing line remains the only geofence polygon construction:

```python
        geofence_poly = footprint.buffer(horizontal_buffer_deg)
```

Do not replace it with client-style centroid inflation or a bounding rectangle.

- [ ] **Step 3: Run Phase 6 tests**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase6_geofence.py -v
```

Expected: PASS.

- [ ] **Step 4: Commit geofence implementation**

```bash
git add utm_core_api.py tests/test_phase6_geofence.py
git commit -m "feat: mark geofences as building volume shapes"
```

## Task 5: Static Frontend Control Tests

**Files:**
- Create: `tests/test_phase7_frontend_controls.py`
- Verify against: `cesium_dashboard.html`

- [ ] **Step 1: Write failing static control tests**

Create `tests/test_phase7_frontend_controls.py`:

```python
from pathlib import Path


HTML = Path(__file__).resolve().parents[1] / "cesium_dashboard.html"


def _html() -> str:
    return HTML.read_text(encoding="utf-8")


def test_3d_page_has_single_start_navigation_trigger() -> None:
    html = _html()
    assert html.count("startNavigation()") == 1
    assert "btn-play-flight" not in html
    assert "Flight demo" not in html


def test_3d_page_exposes_route_actions_and_layer_menu() -> None:
    html = _html()
    assert 'id="route-actions-menu"' in html
    assert 'id="view-layers-menu"' in html
    assert 'data-action="load-2d-route"' in html
    assert 'data-action="reset-view"' in html
    assert 'data-layer-toggle="toggle-nofly"' in html
    assert 'data-layer-toggle="toggle-building-volume"' in html


def test_3d_page_has_stateful_flight_button() -> None:
    html = _html()
    assert 'id="btn-flight-control"' in html
    assert "updateFlightControlButton" in html
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase7_frontend_controls.py -v
```

Expected: FAIL because the current HTML still contains `btn-play-flight`, no menus, and no `btn-flight-control`.

- [ ] **Step 3: Commit failing tests**

```bash
git add tests/test_phase7_frontend_controls.py
git commit -m "test: specify consolidated 3d controls"
```

## Task 6: Frontend Control Consolidation

**Files:**
- Modify: `cesium_dashboard.html`
- Test: `tests/test_phase7_frontend_controls.py`

- [ ] **Step 1: Replace top layer checkboxes with details menu**

Replace the four top-level layer `.toggle-row` blocks with:

```html
        <details class="control-menu" id="view-layers-menu">
            <summary>VIEW LAYERS / 图层</summary>
            <label><input type="checkbox" id="toggle-nofly" data-layer-toggle="toggle-nofly" checked> NFZ / 禁飞区</label>
            <label><input type="checkbox" id="toggle-highrisk" data-layer-toggle="toggle-highrisk" checked> High-risk / 高风险区</label>
            <label><input type="checkbox" id="toggle-electronic-fence" data-layer-toggle="toggle-electronic-fence" checked> Fence / 电子围栏</label>
            <label><input type="checkbox" id="toggle-building-volume" data-layer-toggle="toggle-building-volume"> Buildings / 建筑体积</label>
        </details>
```

- [ ] **Step 2: Replace route action buttons**

Replace the current action row and `btn-load-phase7-route` button with:

```html
            <div class="action-row">
                <button class="btn btn-primary" type="button" id="btn-flight-control" onclick="handleFlightControlClick()" disabled title="请先载入或生成路线">START FLIGHT / 开始飞行</button>
                <details class="control-menu compact" id="route-actions-menu">
                    <summary>ROUTE ACTIONS / 路线</summary>
                    <button type="button" data-action="load-2d-route" onclick="loadSelectedRouteFromPhase7()">LOAD 2D ROUTE / 载入二维路线</button>
                    <button type="button" data-action="reset-view" onclick="resetToPlanningView()">RESET VIEW / 返回初始界面</button>
                </details>
            </div>
```

Remove the later standalone `btn-play-flight` button.

- [ ] **Step 3: Add compact menu CSS**

Add near the existing `.action-row` CSS:

```css
        .control-menu {
            margin: 10px 0;
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 10px;
            background: rgba(255,255,255,0.04);
            overflow: hidden;
        }
        .control-menu summary {
            cursor: pointer;
            padding: 10px 12px;
            font-size: 0.78rem;
            color: #dcebff;
            font-weight: 700;
            list-style: none;
        }
        .control-menu summary::-webkit-details-marker { display: none; }
        .control-menu label,
        .control-menu button {
            display: flex;
            align-items: center;
            gap: 8px;
            width: 100%;
            box-sizing: border-box;
            padding: 9px 12px;
            border: 0;
            border-top: 1px solid rgba(255,255,255,0.06);
            background: transparent;
            color: #cfe0ff;
            font-size: 0.78rem;
            text-align: left;
        }
        .control-menu button { cursor: pointer; }
        .control-menu button:hover { background: rgba(26,115,232,0.18); }
        .control-menu.compact {
            flex: 1;
            margin: 10px 0 0 0;
        }
```

- [ ] **Step 4: Replace navigation button state functions**

Replace `setNavigationButtonsReady` and `setPauseButtonState` with:

```javascript
        function updateFlightControlButton(isReady, titleText) {
            const btn = document.getElementById('btn-flight-control');
            if (!btn) return;
            const ready = Boolean(isReady || currentPlanPayload || currentCandidates.length);
            btn.disabled = !ready;
            if (navigationActive && navigationPaused) {
                btn.innerText = 'RESUME / 继续';
                btn.title = '继续模拟飞行';
            } else if (navigationActive) {
                btn.innerText = 'PAUSE / 暂停';
                btn.title = '暂停模拟飞行';
            } else {
                btn.innerText = 'START FLIGHT / 开始飞行';
                btn.title = titleText || (ready ? '开始 3D 模拟飞行' : '请先载入或生成路线');
            }
        }

        function setNavigationButtonsReady(isReady, titleText) {
            updateFlightControlButton(isReady, titleText);
        }

        function setPauseButtonState(_enabled, _paused) {
            updateFlightControlButton();
        }

        function handleFlightControlClick() {
            if (navigationActive) {
                toggleNavigationPause();
                return;
            }
            startNavigation();
        }
```

- [ ] **Step 5: Run frontend static tests**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase7_frontend_controls.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit frontend consolidation**

```bash
git add cesium_dashboard.html tests/test_phase7_frontend_controls.py
git commit -m "feat: consolidate 3d page controls"
```

## Task 7: Full Verification

**Files:**
- Verify all changed files.

- [ ] **Step 1: Run focused backend and frontend tests**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_phase5_astar_route.py tests/test_phase6_geofence.py tests/test_phase7_frontend_controls.py -v
```

Expected: PASS.

- [ ] **Step 2: Run 3D canyon regression tests**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
pytest tests/test_p2_3d_canyon.py -v
```

Expected: PASS.

- [ ] **Step 3: Inspect final diff**

Run:

```bash
cd /Users/albert/Desktop/毕业设计/UTM_project
git diff --stat HEAD
git diff -- utm_core_api.py tests/test_phase5_astar_route.py tests/test_phase6_geofence.py tests/test_phase7_frontend_controls.py cesium_dashboard.html
```

Expected: only scoped backend, test, and 3D page changes.

- [ ] **Step 4: Optional local browser verification**

If a server is available, run the API and open `cesium_dashboard.html?lite=1&apiBase=http://127.0.0.1:8000` in the browser. Verify:

- There is no duplicate `Flight demo` button.
- The flight button changes from start to pause to resume.
- `Route Actions` exposes load/reset.
- `View Layers` toggles existing layers.
- Generated route and geofences still render.


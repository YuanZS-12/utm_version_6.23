# 3D Controls, Voxel Routing, and Building Geofence Design

## Context

The project has a standalone Cesium 3D page in `cesium_dashboard.html` and Python API logic in `utm_core_api.py`.

Current observations:

- The 3D page has duplicate navigation command surfaces: `START NAVIGATION / 模拟飞行` and `播放穿梭动画 / Flight demo` both call `startNavigation()`.
- Secondary actions such as loading a 2D route and resetting the view are mixed with primary route and flight actions.
- `/api/v1/utm/route` is exposed as the Phase 5 route endpoint and currently reports `phase5_2d_grid_astar`.
- The backend already has a synthetic urban scene with building and bridge volumes.
- `/api/v1/utm/geofence` already emits GeoJSON fences, but the design should make the building-volume source explicit and keep frontend fallback behavior secondary.

## Goals

- Remove duplicate or redundant controls from the 3D page.
- Consolidate related controls into a clean primary-action plus dropdown layout.
- Add voxel-based obstacle detection to route planning so routes avoid building and bridge volumes.
- Generate geofences from actual building or bridge footprint polygons, preserving building shape instead of using rectangular or centroid-style approximations.
- Preserve existing API contracts unless new metadata is needed for clarity.

## Non-Goals

- Replacing Cesium or changing the page into a framework app.
- Integrating live 3D Tiles mesh geometry into backend routing.
- Changing unrelated 2D dashboard controls.
- Refactoring unrelated API endpoints.

## 3D Page Control Design

Use the approved option A: primary action plus menus.

The main planning area should expose:

- One primary `Generate Route` button.
- One stateful flight button that changes label and action by state:
  - `Start Flight` when a route is ready and navigation is idle.
  - `Pause` when navigation is running.
  - `Resume` when navigation is paused.

Remove the duplicate `Flight demo` button because it calls the same `startNavigation()` path as the existing start-navigation button.

Move secondary controls into compact dropdowns:

- `Route Actions`: `Load 2D Route`, `Reset View`.
- `View Layers`: NFZ, high-risk zones, electronic fences, building volumes.

The existing layer toggle behavior should remain unchanged; only the presentation changes. Route loading and reset behavior should continue to call the existing functions.

## Voxel Collision Routing Design

Upgrade `/api/v1/utm/route` to account for 3D obstacle volumes while keeping the public response shape compatible.

The route planner should use the existing synthetic urban scene as the obstacle source. Buildings and bridges should be converted into an occupancy test over a voxel grid:

- Horizontal voxel spacing is based on the requested grid resolution, clamped by the existing route planner policy.
- Vertical samples use route altitude plus scene altitude layers where available.
- Building and bridge footprints are inflated by vehicle radius and a safety buffer.
- A voxel is blocked when its horizontal sample lies within an inflated footprint and its altitude intersects the obstacle volume plus vertical clearance.

A* should skip blocked voxels. After path generation, the smoothed or simplified route should be sampled segment-by-segment to ensure smoothing did not reintroduce collisions. Any candidate failing this post-check should be rejected.

Route metadata should include:

- `collision_policy: "voxel_building_volume"`
- `obstacle_count`
- voxel grid dimensions or sampled grid stats
- post-smoothing collision check result

Tests should cover:

- Waypoints from `/api/v1/utm/route` do not lie inside building or bridge volumes at their route altitude.
- A route whose direct path crosses an obstacle detours around or above the occupied volume.
- Existing no-fly-zone avoidance still works.

## Geofence Generation Design

`/api/v1/utm/geofence` should continue returning:

- `geofences`: GeoJSON FeatureCollection
- `corridor`: GeoJSON FeatureCollection
- `summary`
- `clearance_issues`

Each building geofence should be generated from the selected obstacle footprint using Shapely geometry operations. The source polygon should be the building or bridge footprint from `_scene_to_geojson_collection`; the geofence polygon should be that geometry buffered by the requested horizontal buffer.

The geometry should preserve shape:

- Polygon inputs remain polygon-based.
- MultiPolygon inputs remain MultiPolygon-based.
- Future non-rectangular building shapes should not be collapsed to bounding rectangles.

For frontend compatibility, emitted geofence coordinates should continue to include a third coordinate at `top_alt_m`. Properties should add or preserve:

- `geofence_id`
- `building_id`
- `source_kind`
- `building_height_m`
- `bottom_alt_m`
- `top_alt_m`
- `height_margin_m`
- `horizontal_buffer_m`
- `required_horizontal_clearance_m`
- `required_vertical_clearance_m`
- `horizontal_clearance_m`
- `vertical_clearance_m`
- `clearance_ok`
- `shape_source: "building_volume"`

The Cesium page should prefer API-returned geofence features. Existing client-side simple ring inflation should remain only as a fallback when API geofence features are unavailable.

## Error Handling

- If route planning cannot find a collision-free candidate, return the existing failed status path with a clear message.
- If geofence input has fewer than two path points, keep the existing error response.
- If no buildings fall within the route buffer, return an empty geofence FeatureCollection with a successful status and a summary count of zero.
- Dropdown actions should be disabled or no-op when their underlying prerequisites are missing, matching current button behavior.

## Testing and Verification

Backend tests:

- Add focused tests for voxel obstacle avoidance and post-smoothing collision rejection.
- Extend geofence tests to assert `shape_source`, `bottom_alt_m`, and shape-preserving geometry behavior.
- Keep existing Phase 5 and Phase 6 contract tests passing.

Frontend verification:

- Run the app locally.
- Open the 3D page in the browser.
- Verify the duplicate flight button is gone.
- Verify `Generate Route`, stateful flight control, route dropdown, and layer dropdown work.
- Verify route and geofence rendering still works in lite mode if external 3D Tiles are unavailable.


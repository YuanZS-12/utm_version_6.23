# Unsolved Phase 0 Button Audit

This audit records the current 2D/3D button inventory from `unsolved.docx` before the remaining fixes are completed.

## 2D Page: `dashboard.html`

| Button | Current issue | Fix status | Expected behavior |
| --- | --- | --- | --- |
| `PLAN ROUTE` | Had no loading state and allowed repeat clicks while a request was in flight. | Fixed in current pass. | Disables during route planning, shows `PLANNING...`, restores after success/failure, and reports status in the toast. |
| `◎` current-location icon | Had a handler, but could set the origin outside Hong Kong. | Fixed in current pass. | Uses browser geolocation only when the result is inside Hong Kong bounds; otherwise shows a toast. |
| Route cards | Generated dynamically and bound click handlers correctly. | No code change needed. | Selects the clicked route and updates metrics/map styling. |
| `NFZ ON/OFF` | Missing before the current pass, so 2D no-fly zones had no visible layer control. | Fixed in current pass. | Shows/hides Hong Kong no-fly zone polygons without affecting route layers. |
| `3D VIEW` | Missing before the current pass; users could only enter 3D after a planned route. | Fixed in current pass. | Opens the 3D Hong Kong view and preserves current 2D map state even when no route is selected. |
| `SIMULATE FLIGHT` | Correctly disabled before route generation, but did not preserve map state for 3D. | Fixed in current pass. | Enabled only when a route is selected; stores selected route, geofences, selected route index, map center/zoom, and layer state before opening 3D. |

## 3D Page: `cesium_dashboard.html`

| Button | Current issue | Fix status | Expected behavior |
| --- | --- | --- | --- |
| Sidebar toggle | Bound and functional. | No code change needed yet. | Collapses/expands the left panel and persists state when storage is available. |
| `Show NFZ` toggle | Bound and functional after zones load. | Pending fuller Phase 5 audit. | Shows/hides 3D no-fly zone data source. |
| `Show high-risk` toggle | Bound and functional after zones load. | Pending fuller Phase 5 audit. | Shows/hides high-risk data source. |
| `Show fence` toggle | Bound and functional, but corridor/geofence lifecycle still needs deeper review. | Pending Phase 6-8 fixes. | Shows/hides electronic/geofence entities consistently. |
| `Show buildings` toggle | Bound and functional for fallback building volumes. | Pending fuller Phase 5 audit. | Shows/hides backend building volume layer when active. |
| `Details` safety button | Bound and functional. | No code change needed yet. | Expands/collapses safety score details. |
| `START NAVIGATION` | Bound and functional when a route is loaded, but corridor/geofence lifecycle needs improvement. | Pending Phase 6-8 fixes. | Starts 3D navigation with route, aircraft, HUD, corridor, and geofence visible. |
| `RESET VIEW` | Bound and functional, but reset behavior needs corridor/geofence consistency review. | Pending Phase 8 fixes. | Returns to planning view and resets navigation state. |
| `LOAD 2D ROUTE` | Bound and functional after Phase 8 bridge. | Pending fuller Phase 5 audit. | Loads the selected 2D route from storage or URL route payload. |
| `GENERATE ROUTE` | Bound and functional for 3D route planning. | Pending fuller Phase 5 audit. | Calls backend route planner, renders candidates, route, safety score, and geofence/corridor data. |
| `Flight demo` | Bound to `startNavigation`, but duplicates `START NAVIGATION`. | Pending Phase 5 decision. | Either remains as an alias with clear disabled state, or is removed/disabled if redundant. |
| Route candidate `SELECT` buttons | Generated dynamically and bound through inline handler. | Pending fuller Phase 5 audit. | Selects the requested candidate route and updates route preview/metrics. |
| Building info close `×` | Bound and functional. | No code change needed yet. | Hides the building info panel and clears feature highlight. |

## Bounds Audit

| Page | Current issue | Fix status | Expected behavior |
| --- | --- | --- | --- |
| 2D map | Defaulted to a narrow route area and did not restrict dragging/zooming to Hong Kong. | Fixed in current pass. | Uses Hong Kong center, `maxBounds`, `minZoom`, and `maxZoom`. |
| 3D map | Had a Hong Kong rectangle but used a narrower/custom rectangle and lacked explicit height limits. | Fixed in current pass. | Uses the requested Hong Kong bounding box and camera min/max height correction. |

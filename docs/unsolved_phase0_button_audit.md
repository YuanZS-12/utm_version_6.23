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
| `START NAVIGATION` | Was clickable before a route existed, relying on a warning after click. | Fixed in current pass; corridor lifecycle still pending Phase 6-8. | Disabled until a route is loaded/generated, disabled during navigation, then starts 3D navigation with aircraft/HUD. |
| `PAUSE / RESUME` | Missing before the current pass. | Fixed in current pass. | Enabled only during navigation; pauses/resumes Cesium clock while keeping route, air corridor, and geofence visible. |
| `RESET VIEW` | Bound and functional, but reset behavior needs corridor/geofence consistency review. | Pending Phase 8 fixes. | Returns to planning view and resets navigation state. |
| `LOAD 2D ROUTE` | Had no loading state during geofence generation. | Fixed in current pass. | Disables while loading, shows loading text, then enables navigation when the selected 2D route is ready. |
| `GENERATE ROUTE` | Had limited loading/duplicate-click protection. | Fixed in current pass. | Disables while planning, shows loading text, renders candidates, and enables navigation only after success. |
| `Flight demo` | Bound to `startNavigation`, but duplicated `START NAVIGATION` without initial disabled state. | Fixed in current pass as a deliberate alias. | Disabled until a route is ready, then acts as a secondary start-navigation button. |
| Route candidate `SELECT` buttons | Generated dynamically and bound through inline handler. | Pending fuller Phase 5 audit. | Selects the requested candidate route and updates route preview/metrics. |
| Building info close `×` | Bound and functional. | No code change needed yet. | Hides the building info panel and clears feature highlight. |

## Bounds Audit

| Page | Current issue | Fix status | Expected behavior |
| --- | --- | --- | --- |
| 2D map | Defaulted to a narrow route area and did not restrict dragging/zooming to Hong Kong. | Fixed in current pass. | Uses Hong Kong center, `maxBounds`, `minZoom`, and `maxZoom`. |
| 3D map | Had a Hong Kong rectangle but used a narrower/custom rectangle and lacked explicit height limits. | Fixed in current pass. | Uses the requested Hong Kong bounding box and camera min/max height correction. |

## 3D Simulation Layer Lifecycle

| Layer | Current issue | Fix status | Expected behavior |
| --- | --- | --- | --- |
| Air corridor | `uavCorridorEntity` existed but navigation deliberately left it empty, so simulated flight had no visible air corridor. | Fixed in current pass. | `START NAVIGATION` creates a semi-transparent cyan corridor with route width and vertical extrusion; reset/route switch clears it through existing navigation cleanup. |
| Building geofence | Existing Phase 8 bridge could render Phase 6 geofences, but did not index them for route/current-position risk checks. | Fixed in current pass; pause/stop lifecycle still pending Phase 8. | Geofence remains visually distinct from 2D no-fly zones and air corridor, route intersections are counted, and live navigation can show `BUILDING GEOFENCE RISK`. |

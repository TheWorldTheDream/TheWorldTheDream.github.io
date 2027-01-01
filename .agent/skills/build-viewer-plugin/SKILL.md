---
name: build-viewer-plugin
description: Build, test or debug TheWorld Viewer v1 plugins. Use for Rust/WASM camera controllers, stackable overlays, cross-site GLB asset libraries, or a trusted built-in mode for this repository.
---

# Build a TheWorld Viewer plugin

Read [the v1 contract](../../../docs/VIEWER_PLUGINS.md) and [manifest schema](../../../schemas/plugin.schema.json). Choose the least powerful interface that fits the requested behavior.

- **Controller** owns the camera. Start with [flight](../../../plugins/examples/flight/plugin.json) and [its Rust source](../../../plugins/examples/flight/flight.rs). Set the camera every tick, including the zero-time activation tick. Set focus for streaming and overlays. For a chase camera, set `cameraControls` to `follow` so right-drag, wheel zoom and a double-click reset do not steer the vehicle.
- **Overlay** adds objects to a running controller. Adapt [wingman](../../../plugins/examples/wingman/plugin.json) and [its Rust source](../../../plugins/examples/wingman/wingman.rs). Use only `tw.pose`. Set `frame` to `leader` for formation offsets (+X right, +Y up, −Z ahead), or leave it at `world` for fixed positions. Resolve exported assets via `imports`, retaining the provider's base URL.
- **Library** shares assets without executable code. Adapt [hangar](../../../plugins/examples/hangar/plugin.json). Include the source, license and attribution for each asset. For a self-contained GLB, embed its textures and buffers.
- **Trusted built-in** is a reviewed local module registered in [the built-in catalog](../../../plugins/builtin/catalog.js). Follow a sibling controller's lifecycle and leave renderer ownership with the host. Respect `ctx.signal` when loading asynchronously. Release acquired model leases on failure and disposal. Never load remote JavaScript into the Viewer.

Give the plugin its own ID and directory. Choose `simulation`, `game` or `environment` for its category. Reuse `builtin:drive` for the CC0 car or select another documented model. Check metres, Y-up, north along -Z, YXZ radians, missing ground/water and zero model slots. A bare WASM URL provides no slots. Use a manifest when the plugin needs models. A provider's code remains inactive when importing its assets.

The host measures plugin downloads directly. Keep each manifest within 64 KiB, WASM within 4 MiB and GLB within 16 MiB. Report their sizes. For cross-origin assets, test both known and unknown content lengths. Verify cancellation while the module and a shared model are still loading, including a switch back to the previous controller. Confirm that reusing an aircraft in two slots issues one model request. Built-ins can use `ctx.acquireModel` to share downloads and progress automatically.

Build the requested WASM with a bounded memory, using the command in the guide. `npm run build:viewer-wasm` rebuilds only the repository's registered modules. Run `npm run test:viewer` after changes to the host or examples. Serve locally via `npm run dev`, open `/viewer.html?panel=plugins`, inspect the manifest and activate it. Check that changing the view preserves auto tours, inspect the global collision switch in scene settings, and test overlay composition, stop, removal, activation after a failure and any requested cross-origin imports. Report exact URLs, build steps, test results and remaining limitations. Keep public deployment separate unless requested.

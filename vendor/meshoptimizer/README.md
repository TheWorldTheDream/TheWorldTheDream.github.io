# meshoptimizer 1.3.0

MIT, Arseny Kapoulkine. Copied from the [meshoptimizer npm package](https://registry.npmjs.org/meshoptimizer/-/meshoptimizer-1.3.0.tgz) using `npm pack --ignore-scripts meshoptimizer@1.3.0`.

```
sha512-2oZqMAcEEiCtXWUjIGtZ71oPx1B0ZxYGTqIKsXB1wzWFhleNsCFxQuUJzgCV706bRcwPWtMGf1odmQvAcqKkIw==
```

* The SDK loads `meshopt_decoder.mjs` on demand. `meshopt_decoder_reference.js` is shipped as `meshopt_decoder_reference.mjs` for environments without WebAssembly.
* `pipeline/vendor/meshoptimizer/meshopt_encoder.mjs` is the upstream `meshopt_encoder.js`. Both directories contain the upstream license. No npm install is needed in the city publishing workflow.

If standard GLBs exceed the Pages budget, the publisher can encode static metro context with [EXT_meshopt_compression](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_meshopt_compression). The `contextCompression` field of `release.json` signals this. The publisher decodes and checks each buffer view byte for byte. All repository source assets and their hashes stay unchanged. For independent viewers loading these transport files, configure [GLTFLoader.setMeshoptDecoder](https://threejs.org/docs/#examples/en/loaders/GLTFLoader) or use the original GLBs from Git.

Run `node pipeline/stage_city_pages.mjs --city-root PATH --compress-context --report` to test compressed staging without writing any assets.

# Prius Hybrid

[Open Robotics · Prius Hybrid](https://app.gazebosim.org/OpenRobotics/fuel/models/Prius%20Hybrid)
is published under [CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/).
The [Gazebo Fuel record](https://fuel.gazebosim.org/1.0/OpenRobotics/models/Prius%20Hybrid) lists version 3.
This model and its embedded textures retain their CC0 terms independently of the surrounding project.

TheWorld uses a Blender conversion of the Open Robotics asset from the AXIO
public vehicle samples. The source GLB has SHA-256
`a314494080eed12f45b040e27ed836a49f1e258a6a5ec943fa43882c62e04f76`.
The conversion rotates positions, normals and wheel pivots from X-forward,
Z-up to −Z-forward, Y-up in metres. It retains the cabin, window glass,
steering wheel and four tyre assemblies. No fetch to Gazebo is needed at runtime.

[`prius-hybrid.glb`](prius-hybrid.glb) uses `EXT_texture_webp` for three
embedded lossless textures. Its 751,020 bytes have SHA-256
`9d1542cda308fd00bad2e56c5f270c7956f30b7c31c5297eeaac7455c3574532`.
For importers without WebP support, the [original PNG conversion](https://github.com/TheWorldTheDream/TheWorldTheDream.github.io/blob/b8b324a7fcebbbd0108821735125c1872c090a5b/plugins/models/prius-hybrid.glb)
has 1,273,816 bytes and SHA-256
`6669413ffa694e4406d9fc3edb07a9259f9bb5d4bc463b46e90a87a98783d5f6`.

To reproduce the browser model from a checkout with that commit, install
`cwebp` (libwebp 1.6.0) and FFmpeg and run the following at the repository
root. The packer verifies the input digest and every decoded RGBA pixel.
It copies all geometry buffers unchanged.

```sh
git show b8b324a7fcebbbd0108821735125c1872c090a5b:plugins/models/prius-hybrid.glb | node pipeline/pack_drive_car.mjs
```

The ambient traffic proxy [prius-traffic.glb](prius-traffic.glb) is a
CC0 derivative of the same mesh, with 227 triangles, one primitive and
vertex colours. Its 6,812 bytes contain no cabin geometry or images. Its
SHA-256 is `eb8a67f6ee4e975220415515643125aba1c31e045c371213d38f60149bb84065`.
To rebuild, run `npm ci --ignore-scripts --prefix pipeline/virtual-geometry`
and `npm run build:traffic`. The Viewer reuses the proxy for background
instances. Only Drive and plugins referencing `builtin:drive` need the
full model. The plate reading “TW · 042” is fictional and added by the Viewer.

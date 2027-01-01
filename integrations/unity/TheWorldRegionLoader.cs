// TheWorld Administrative Region Loader for Unity (Unity 2022 LTS / Unity 6 · URP / HDRP)
// Dependencies: Unity Official `com.unity.cloud.gltfast` package (Window -> Package Manager -> Add by name: com.unity.cloud.gltfast)
// Alternative Zero-Code Option: Paste `<baseUrl>/<regionId>/tileset.json` directly into Cesium for Unity `Cesium3DTileset`!

using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Networking;
using GLTFast;

namespace TheWorld
{
    [Serializable]
    public class Wgs84Origin { public double lon; public double lat; public double altM; }

    [Serializable]
    public class BaseLayerSet
    {
        public LodFiles terrain;
        public string water;
        public string roads;
        public string roadNetwork;
        public string airfield;
        public string airfieldNetwork;
        public LodFiles buildings;
    }

    [Serializable]
    public class LodFiles { public string low; public string mid; public string high; }

    [Serializable]
    public class UnityTransformSpec
    {
        public float[] positionM;
        public float[] worldEnuPositionM;
        public float[] rotationEulerDeg;
        public float[] scale;
    }

    [Serializable]
    public class EngineLandmarkEntry
    {
        public string id;
        public string name;
        public string nameEn;
        public string file;
        public UnityTransformSpec unity;
    }

    [Serializable]
    public class EngineRegionManifest
    {
        public string regionId;
        public string nameEn;
        public Wgs84Origin wgs84Origin;
        public BaseLayerSet baseLayers;
        public EngineLandmarkEntry[] landmarks;
    }

    public enum WorldLodTier { Low, Mid, High }

    public class TheWorldRegionLoader : MonoBehaviour
    {
        [Header("TheWorld GitHub Pages or Local StreamingAssets URL")]
        public string baseUrl = "https://theworld-3d.github.io/theworld/";
        public string regionId = "asia/china/zhejiang/hangzhou/xiaoshan";
        public WorldLodTier lod = WorldLodTier.High;
        public bool generateMeshColliders = true;

        public EngineRegionManifest LoadedManifest { get; private set; }

        private async void Start()
        {
            await LoadRegionAsync(regionId, lod);
        }

        public async Task LoadRegionAsync(string targetRegionId, WorldLodTier tier)
        {
            string regionBase = $"{baseUrl.TrimEnd('/')}/{targetRegionId.Trim('/')}/";
            string manifestJson = await FetchTextAsync(regionBase + "engine-manifest.json");
            LoadedManifest = JsonUtility.FromJson<EngineRegionManifest>(manifestJson);

            var root = new GameObject($"TheWorld_{targetRegionId.Replace('/', '_')}");
            root.transform.SetParent(transform, false);

            var tasks = new List<Task>();
            string terrainRel = tier == WorldLodTier.Low
                ? LoadedManifest.baseLayers.terrain.low
                : LoadedManifest.baseLayers.terrain.mid;
            string buildingRel = tier == WorldLodTier.Low
                ? LoadedManifest.baseLayers.buildings.low
                : LoadedManifest.baseLayers.buildings.mid;

            tasks.Add(LoadGlbLayerAsync(regionBase + terrainRel, "Terrain", root.transform, true));
            if (!string.IsNullOrEmpty(LoadedManifest.baseLayers.water))
                tasks.Add(LoadGlbLayerAsync(regionBase + LoadedManifest.baseLayers.water, "Water", root.transform, false));
            if (tier != WorldLodTier.Low && !string.IsNullOrEmpty(LoadedManifest.baseLayers.roads))
                tasks.Add(LoadGlbLayerAsync(regionBase + LoadedManifest.baseLayers.roads, "Roads", root.transform, true));
            if (!string.IsNullOrEmpty(LoadedManifest.baseLayers.airfield))
                tasks.Add(LoadGlbLayerAsync(regionBase + LoadedManifest.baseLayers.airfield, "Airfield", root.transform, true));
            tasks.Add(LoadGlbLayerAsync(regionBase + buildingRel, "Buildings", root.transform, generateMeshColliders));

            if (tier == WorldLodTier.High && LoadedManifest.landmarks != null)
            {
                var lmGroup = new GameObject("Landmarks_LoD3").transform;
                lmGroup.SetParent(root.transform, false);
                foreach (var lm in LoadedManifest.landmarks)
                {
                    tasks.Add(LoadLandmarkAsync(regionBase, lm, lmGroup));
                }
            }

            await Task.WhenAll(tasks);
            Debug.Log($"[TheWorld] Loaded {targetRegionId} ({tier}) in Unity.");
        }

        private async Task LoadLandmarkAsync(string regionBase, EngineLandmarkEntry lm, Transform parent)
        {
            var holder = new GameObject(lm.id);
            holder.transform.SetParent(parent, false);
            // glTFast converts glTF right-handed (+X, +Y, +Z) -> Unity left-handed (-X, +Y, +Z)
            var p = lm.unity.positionM;
            var r = lm.unity.rotationEulerDeg;
            var s = lm.unity.scale;
            holder.transform.localPosition = new Vector3(p[0], p[1], p[2]);
            holder.transform.localEulerAngles = new Vector3(r[0], r[1], r[2]);
            holder.transform.localScale = new Vector3(s[0], s[1], s[2]);

            await LoadGlbLayerAsync(regionBase + lm.file, lm.nameEn, holder.transform, generateMeshColliders);
        }

        private async Task LoadGlbLayerAsync(string url, string nodeName, Transform parent, bool addColliders)
        {
            var gltf = new GltfImport();
            bool ok = await gltf.Load(url);
            if (!ok)
            {
                Debug.LogWarning($"[TheWorld] Failed loading GLB: {url}");
                return;
            }
            var go = new GameObject(nodeName);
            go.transform.SetParent(parent, false);
            await gltf.InstantiateMainSceneAsync(go.transform);

            if (addColliders)
            {
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                {
                    if (mf.sharedMesh != null && mf.GetComponent<Collider>() == null)
                    {
                        var mc = mf.gameObject.AddComponent<MeshCollider>();
                        mc.sharedMesh = mf.sharedMesh;
                    }
                }
            }
        }

        public Vector3 Wgs84ToUnityLocal(double lon, double lat, double altM = 0)
        {
            if (LoadedManifest == null) return Vector3.zero;
            double latR = LoadedManifest.wgs84Origin.lat * Math.PI / 180.0;
            double mPerLat = 111132.92 - 559.82 * Math.Cos(2 * latR) + 1.175 * Math.Cos(4 * latR);
            double mPerLon = 111412.84 * Math.Cos(latR) - 93.5 * Math.Cos(3 * latR);
            float east = (float)((lon - LoadedManifest.wgs84Origin.lon) * mPerLon);
            float north = (float)((lat - LoadedManifest.wgs84Origin.lat) * mPerLat);
            float up = (float)(altM - LoadedManifest.wgs84Origin.altM);
            // Matches glTFast root frame (-X East, +Y Up, -Z North)
            return new Vector3(-east, up, -north);
        }

        private static async Task<string> FetchTextAsync(string url)
        {
            using var req = UnityWebRequest.Get(url);
            var op = req.SendWebRequest();
            while (!op.isDone) await Task.Yield();
            if (req.result != UnityWebRequest.Result.Success)
                throw new Exception($"HTTP error fetching {url}: {req.error}");
            return req.downloadHandler.text;
        }
    }
}

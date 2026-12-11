import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
const [sourceRoot,output] = process.argv.slice(2);
if(!sourceRoot||!output)throw new Error('Usage: node live/build.mjs <source root> <worker destination>');
const read=path=>readFile(resolve(sourceRoot,path),'utf8');
const safe=text=>text.replace(/<\/script/gi,'<\\/script');
// Leaflet is inlined into both HTML pages so the dispatcher map never depends on a CDN.
const leafletCss=await read('static/vendor/leaflet/leaflet.css');
const leafletJs=await read('static/vendor/leaflet/leaflet.js');
const inlineLeaflet=html=>html
 .replace(/<link rel="stylesheet" href="https:\/\/unpkg\.com\/leaflet@1\.9\.4\/dist\/leaflet\.css"[^>]*>/,()=>`<style data-vendor="leaflet">${leafletCss}</style>`)
 .replace(/<script src="https:\/\/unpkg\.com\/leaflet@1\.9\.4\/dist\/leaflet\.js"[^>]*><\/script>/,()=>`<script data-vendor="leaflet">${safe(leafletJs)}</script>`);
const vendorBase=html=>html.replace('<head>',()=>`<head><script>window.FLEET_VENDOR_BASE='/static/vendor/';</script>`);
const routes=await read('data/uae_routes.json');
const pages={
 FLEET_LIVE_HTML:vendorBase(inlineLeaflet(await read('live/pilot.html'))),
 FLEET_DEMO_HTML:vendorBase(inlineLeaflet(await read('fleetrelay.html'))),
 FLEET_3D_HTML:vendorBase(await read('fleet3d.html')).replace('<script id="routeData" type="application/json"></script>',()=>`<script id="routeData" type="application/json">${routes.replace(/<\//g,'<\\/')}</script>`),
 FLEET_MAP_JSON:await read('al_ain_map.json'),
 VENDOR_MAPLIBRE_JS:await read('static/vendor/maplibre/maplibre-gl.js'),
 VENDOR_MAPLIBRE_CSS:await read('static/vendor/maplibre/maplibre-gl.css'),
 VENDOR_THREE_JS:await read('static/vendor/three/three.module.min.js'),
};
let worker=await read('live/worker.mjs');
for(const [marker,asset] of Object.entries(pages)){
 const slot="'<!--"+marker+"-->'";
 if(!worker.includes(slot))throw new Error('Missing worker slot '+marker);
 worker=worker.replace(slot,()=>JSON.stringify(asset));
}
await mkdir(resolve(output,'..'),{recursive:true});
await writeFile(output,worker);

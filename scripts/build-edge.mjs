import {mkdir,readFile,writeFile} from "node:fs/promises";
const files={"index.html":"text/html; charset=utf-8","theme.css":"text/css","dashboard.js":"text/javascript","hosted.js":"text/javascript","drill.js":"text/javascript","evidence.json":"application/json"};
const assets={};
for(const [name,type] of Object.entries(files))assets["/"+name]={body:await readFile("public/"+name,"utf8"),type};
await mkdir("dist/server",{recursive:true});
await writeFile("dist/server/index.js","const ASSETS="+JSON.stringify(assets)+";\n"+await readFile("edge/hosted-lab.mjs","utf8")+"\n"+await readFile("edge/worker.mjs","utf8"));

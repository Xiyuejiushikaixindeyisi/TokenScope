import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';
const here=path.dirname(fileURLToPath(import.meta.url)),projectDir=path.resolve(here,'..');
const workspaceDir='C:/Users/ALIENWARE/Desktop';
const deliveryDir=path.join(workspaceDir,'TokenScope_V4_三页汇报_20261119');
const validationDir=path.join(workspaceDir,'.TokenScope_V4_PPT_validation_20261119');
const SKILL_DIR='C:/Users/ALIENWARE/.codex/plugins/cache/openai-primary-runtime/presentations/26.1111.10934/skills/presentations';
process.env.RUNTIME_NODE_MODULES='C:/Users/ALIENWARE/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
process.env.RUNTIME_NODE='C:/Users/ALIENWARE/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe';
const {finalizePresentation}=await import(pathToFileURL(path.join(SKILL_DIR,'container_tools/artifact_tool_utils.mjs')).href);
const finalPath=path.join(deliveryDir,'TokenScope_V4_三页汇报_可编辑.pptx');
await fs.mkdir(path.dirname(finalPath),{recursive:true});
await fs.mkdir(validationDir,{recursive:true});
await fs.copyFile(path.join(projectDir,'build/candidate-spaced.pptx'),path.join(validationDir,'candidate.pptx'));
const result=await finalizePresentation({
 workspaceDir,candidatePath:path.join(validationDir,'candidate.pptx'),finalPath,
 pythonExecutable:'C:/Users/ALIENWARE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe',
 integrityValidatorPath:path.join(SKILL_DIR,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(SKILL_DIR,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','15240000,8572500','--validate-bullet-geometry','--validate-heading-fit'],
 explicitTotalSlideCount:3,requiredNativeTableOwnerSlides:[],requiredNativeChartOwnerSlides:[],
 fontPolicy:{basis:'design',families:['Microsoft YaHei','Consolas']},
 verifyArtifactToolImport:true,receiptPath:path.join(validationDir,'final-spaced.validation.json')
});
await fs.copyFile(path.join(validationDir,'final-spaced.validation.json'),path.join(projectDir,'build/final-spaced.validation.json'));
await fs.mkdir(path.join(projectDir,'output'),{recursive:true});
await fs.copyFile(finalPath,path.join(projectDir,'output/TokenScope_V4_三页汇报_可编辑.pptx'));
console.log(JSON.stringify(result,null,2));

// Mock the documented KWin interfaces; verifies signals and filtering.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
function signal() {
    const handlers = [];
    return {connect: fn => handlers.push(fn), emit: (...args) => handlers.forEach(f => f(...args))};
}
function window(id, resourceClass, output, pid=123) {
    return {internalId:id, resourceClass, output:{name:output}, pid, normalWindow:true,
            outputChanged:signal(), windowClassChanged:signal()};
}
const a = window("1","io.github.alacrittymonitorfont.w"+"a".repeat(32),"eDP-1");
const b = window("2","io.github.alacrittymonitorfont.w"+"b".repeat(32),"DP-3");
const other = window("3","firefox","eDP-1");
const calls = [];
const workspace = {stackingOrder:[a,other], windowAdded:signal(), windowRemoved:signal(),
                   screensChanged:signal(), windowActivated:signal()};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../kwin-script/contents/code/main.js"),"utf8"),
    {workspace,callDBus:(...args)=>calls.push(args.slice(3)),print:()=>{}});
assert.deepEqual(calls,[["Observe","a".repeat(32),"123","eDP-1"]]);
workspace.windowAdded.emit(b);
assert.deepEqual(calls.at(-1),["Observe","b".repeat(32),"123","DP-3"]);
a.output.name="DP-3"; a.outputChanged.emit();
assert.deepEqual(calls.at(-1),["Observe","a".repeat(32),"123","DP-3"]);
const n=calls.length;
a.outputChanged.emit(); other.outputChanged.emit();
assert.equal(calls.length,n);
workspace.windowRemoved.emit(b);
assert.deepEqual(calls.at(-1),["Forget","b".repeat(32),"123"]);
console.log("KWin mock tests passed");
